"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { Card, CardHeader, Pulse } from "@/components/card";
import { ClassPlan } from "@/components/class-plan";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_LINK, BTN_PRIMARY, BTN_SECONDARY } from "@/components/ui";
import { useScopedResource } from "@/components/use-scoped-resource";
import * as api from "@/lib/api";
import type { FinanceTransaction, Holding } from "@/lib/api";
import { currentMonth } from "@/lib/finance";
import { formatDate, formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import {
  expectedValue,
  matchCredits,
  maturedHoldings,
  maturedOn,
  monthsToSearch,
  redeemedAmount,
} from "@/lib/matured";

import { LeftoverCard } from "../fechamento/leftover-card";

/** Os lançamentos dos meses pedidos ("2026-11,2026-12"); nenhum mês, nenhuma leitura. */
async function loadTransactions(months: string): Promise<FinanceTransaction[]> {
  const asked = months.split(",").filter(Boolean);
  const found = await Promise.all(asked.map((month) => api.listFinanceTransactions({ month })));
  return found.flat();
}

type Matured = ReturnType<typeof maturedHoldings>["waiting"][number];

type Props = {
  holdings: Holding[];
  hidden: boolean;
  onOpen: (holding: Holding) => void;
  onChanged: () => Promise<void>;
};

/** O que venceu: registrar o resgate pelo dinheiro que caiu e ver para onde ele pode ir. */
export function MaturedCard(props: Props) {
  const today = todayIso();
  const { waiting, recent } = maturedHoldings(props.holdings, today);
  if (waiting.length === 0 && recent.length === 0) return null;
  return <Matureds {...props} months={monthsToSearch(waiting, today).join(",")} />;
}

function Matureds({ holdings, hidden, onOpen, onChanged, months }: Props & { months: string }) {
  const today = todayIso();
  const { waiting, recent } = maturedHoldings(holdings, today);
  const load = useCallback(() => loadTransactions(months), [months]);
  // Sem Finanças (ou com a leitura falhando) ainda dá para registrar pelo valor.
  const { state } = useScopedResource(load, months);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const credits = state.kind === "ready" ? matchCredits(holdings, state.data, today) : new Map();

  async function redeem(holding: Matured, credit: FinanceTransaction) {
    setBusy(true);
    setError(null);
    try {
      await api.redeemHolding(holding.id, { on: credit.posted_on, amount: credit.amount });
      try {
        await api.markOwnMoney(credit.id);
      } catch {
        setError(
          "O resgate foi registrado, mas a entrada ainda conta como renda. Marque em Finanças, Para resolver.",
        );
      }
      api.financeChanged();
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível registrar o resgate.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div id="venceu" className="scroll-mt-24">
      <Card labelledBy="venceu-titulo">
        <CardHeader
          id="venceu-titulo"
          title="Venceu"
          subtitle={
            waiting.length > 0
              ? "Confirme o dinheiro que caiu na conta para encerrar o investimento."
              : "Resgate registrado. Veja para onde o dinheiro pode ir."
          }
        />
        <ul className="divide-line divide-y">
          {waiting.map((holding) => (
            <WaitingRow
              key={holding.id}
              holding={holding}
              credit={credits.get(holding.id) ?? null}
              searching={state.kind === "loading"}
              hidden={hidden}
              busy={busy}
              onRedeem={(credit) => void redeem(holding, credit)}
              onOpen={() => onOpen(holding)}
            />
          ))}
          {recent.map((holding) => (
            <RecentRow key={holding.id} holding={holding} hidden={hidden} />
          ))}
        </ul>
        <p role="alert" className="text-loss text-sm empty:hidden">
          {error}
        </p>
      </Card>
    </div>
  );
}

export function WaitingRow({
  holding,
  credit,
  searching,
  hidden,
  busy,
  onRedeem,
  onOpen,
}: {
  holding: Matured;
  credit: FinanceTransaction | null;
  searching: boolean;
  hidden: boolean;
  busy: boolean;
  onRedeem: (credit: FinanceTransaction) => void;
  onOpen: () => void;
}) {
  const money = (value: string) => formatMoney(value, holding.currency, hidden);
  return (
    <li className="flex flex-col gap-2 py-3 text-sm">
      <span>
        <span className="font-medium break-words">{holding.name}</span>
        <span className="text-muted block">
          {maturedOn(holding)} · esperado perto de {money(expectedValue(holding))}
        </span>
      </span>
      {credit ? (
        <span>
          Caíram <strong className="tabular-nums">{money(credit.amount)}</strong> em{" "}
          {formatDate(credit.posted_on)}: <q className="break-words">{credit.description}</q>
        </span>
      ) : (
        <span className="text-muted">
          {searching
            ? "Procurando o dinheiro no extrato…"
            : "Nenhuma entrada parecida no extrato. Importe o extrato ou registre pelo valor."}
        </span>
      )}
      <span className="flex flex-wrap items-center gap-2">
        {credit && !hidden && (
          <button
            type="button"
            disabled={busy}
            onClick={() => onRedeem(credit)}
            aria-label={`É o resgate de ${holding.name}: encerrar`}
            className={BTN_PRIMARY}
          >
            {busy ? "Registrando…" : "É este, encerrar"}
          </button>
        )}
        {credit && hidden && (
          <span className="text-muted">Mostre os valores para confirmar o resgate.</span>
        )}
        <button
          type="button"
          onClick={onOpen}
          aria-label={`Registrar outro valor em ${holding.name}`}
          className={BTN_SECONDARY}
        >
          {credit ? "Não é este" : "Registrar pelo valor"}
        </button>
      </span>
    </li>
  );
}

function RecentRow({ holding, hidden }: { holding: Matured; hidden: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="flex flex-col gap-3 py-3 text-sm">
      <span className="flex flex-wrap items-center justify-between gap-3">
        <span>
          <span className="font-medium break-words">{holding.name}</span>
          <span className="text-muted block">{maturedOn(holding)} · encerrado</span>
        </span>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          aria-label={`Para onde vai o dinheiro de ${holding.name}`}
          className={BTN_SECONDARY}
        >
          {open ? "Fechar" : "Para onde vai?"}
        </button>
      </span>
      {open && <Destination holdingId={holding.id} hidden={hidden} />}
    </li>
  );
}

/** Uma ordem para o valor (reserva, dívida cara, objetivos), as classes abaixo da meta e o reaplicar. */
function Destination({ holdingId, hidden }: { holdingId: string; hidden: boolean }) {
  const { quotes } = usePortfolio();
  const load = useCallback(async () => {
    const [detail, finance] = await Promise.all([
      api.getHolding(holdingId, false),
      api.getFinanceSummary(currentMonth()),
    ]);
    return { amount: redeemedAmount(detail.entries), finance };
  }, [holdingId]);
  const { state, reload } = useScopedResource(load, holdingId);
  if (state.kind === "loading") return <Pulse label="Montando a sugestão…" className="h-40" />;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  const { amount, finance } = state.data;
  if (amount === null) return <p className="text-muted">Sem o valor do resgate registrado.</p>;
  return (
    <div className="flex flex-col gap-5">
      <LeftoverCard leftover={amount} finance={finance} hidden={hidden} redeemed />
      <div className="flex flex-col gap-2">
        <h3 className="font-semibold">Se for tudo para investir</h3>
        <ClassPlan amount={amount} hidden={hidden} quotes={quotes} />
      </div>
      <p>
        Vai reaplicar em renda fixa?{" "}
        <Link href="/renda-fixa/comparador" className={BTN_LINK}>
          Comparar as taxas
        </Link>
      </p>
    </div>
  );
}
