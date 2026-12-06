"use client";

import { useConfirm } from "@/components/confirm-dialog";
import { useState } from "react";

import { StatRow } from "@/components/charts/stat-row";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { ShowMore } from "@/components/show-more";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { LendingSettlement, LendingYear } from "@/lib/api";
import { formatDate, formatMoney, formatQuantity } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { lendingByTicker } from "@/lib/lending-summary";

import { LendingUpload } from "./lending-upload";

const SHOWN = 8;
const CARD = "bg-surface flex flex-col gap-3 rounded-2xl p-5";
const TITLE = "font-display text-lg font-semibold";

export function LendingView() {
  const { hidden, offline, activePortfolioId } = usePortfolio();
  // A lista é da carteira em uso: trocar de carteira remonta e lê de novo.
  return <Lending key={activePortfolioId ?? "main"} hidden={hidden} offline={offline} />;
}

function Lending({ hidden, offline }: { hidden: boolean; offline: boolean }) {
  const lending = useResource(api.getLending);
  const [visible, setVisible] = useState(SHOWN);
  const [error, setError] = useState<string | null>(null);
  const ask = useConfirm();

  async function remove(item: LendingSettlement) {
    const question = `Apagar o contrato de ${item.ticker} liquidado em ${formatDate(item.settled_on)}?`;
    if (!(await ask(question, { confirmLabel: "Apagar", title: "Apagar contrato" }))) return;
    setError(null);
    try {
      await api.deleteLendingSettlement(item.id);
      await lending.reload();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Não foi possível apagar.");
    }
  }

  async function removeNote(item: LendingSettlement) {
    const question = `Apagar todos os contratos da nota ${item.note_number}? Use se enviou o arquivo errado.`;
    if (!(await ask(question, { confirmLabel: "Apagar", title: "Apagar contrato" }))) return;
    setError(null);
    try {
      await api.deleteLendingNote(item.note_number);
      await lending.reload();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Não foi possível apagar.");
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <h1 className="sr-only">Aluguel de ações</h1>
      <p className="text-muted max-w-prose">
        O que você emprestou e quanto rendeu, pelas notas de empréstimo da corretora. As ações
        emprestadas continuam contando na carteira. O aluguel ainda não entra nos proventos nem no
        imposto de renda.
      </p>
      <LendingUpload offline={offline} onSaved={lending.reload} />
      {error && (
        <p role="alert" className="bg-warn-bg text-warn-ink rounded-2xl p-4 text-sm">
          {error}
        </p>
      )}
      {lending.state.kind === "loading" && (
        <div role="status" aria-label="Carregando o aluguel" className="animate-pulse">
          <div className="bg-surface h-40 rounded-2xl" />
        </div>
      )}
      {lending.state.kind === "error" && (
        <LoadError message={lending.state.message} onRetry={lending.reload} />
      )}
      {lending.state.kind === "ready" &&
        (lending.state.data.settlements.length === 0 ? (
          <p className="bg-surface text-muted rounded-2xl p-5 text-sm">
            Nenhum contrato ainda. Envie acima a primeira nota de empréstimo.
          </p>
        ) : (
          <>
            <Open items={lending.state.data.open} hidden={hidden} />
            <ByTicker items={lending.state.data.settlements} hidden={hidden} />
            {lending.state.data.years.map((year) => (
              <Year key={year.year} total={year} hidden={hidden} />
            ))}
            <section aria-labelledby="liquidacoes" className={CARD}>
              <h2 id="liquidacoes" className={TITLE}>
                Contratos das notas
              </h2>
              <ul className="divide-line divide-y">
                {lending.state.data.settlements.slice(0, visible).map((item) => (
                  <Settlement
                    key={item.id}
                    item={item}
                    hidden={hidden}
                    onDelete={() => void remove(item)}
                    onDeleteNote={() => void removeNote(item)}
                  />
                ))}
              </ul>
              {lending.state.data.settlements.length > visible && (
                <ShowMore
                  remaining={lending.state.data.settlements.length - visible}
                  onClick={() => setVisible((count) => count + SHOWN)}
                />
              )}
            </section>
          </>
        ))}
    </div>
  );
}

function ByTicker({ items, hidden }: { items: LendingSettlement[]; hidden: boolean }) {
  const rows = lendingByTicker(items, todayIso());
  if (rows.length === 0) return null;
  return (
    <section aria-labelledby="por-ativo" className={CARD}>
      <h2 id="por-ativo" className={TITLE}>
        Por ativo nos últimos 12 meses
      </h2>
      <p className="text-muted text-sm">
        O que cada ativo emprestado rendeu, líquido, pelos contratos liquidados no período.
      </p>
      <ul className="divide-line divide-y">
        {rows.map((row) => (
          <li key={row.ticker} className="flex flex-wrap justify-between gap-x-4 gap-y-1 py-2">
            <span className="font-semibold">
              {row.ticker}{" "}
              <span className="text-muted font-normal">
                {row.contracts} {row.contracts === 1 ? "contrato" : "contratos"}
              </span>
            </span>
            <span className="tabular-nums">{formatMoney(row.net, "BRL", hidden)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Open({ items, hidden }: { items: LendingSettlement[]; hidden: boolean }) {
  const today = todayIso();
  return (
    <section aria-labelledby="emprestado" className={CARD}>
      <h2 id="emprestado" className={TITLE}>
        Ainda emprestado
      </h2>
      <p className="text-muted text-sm">
        Pelo que sobrou na última nota de cada contrato. Contrato sem nota não aparece. Se o prazo
        já venceu, envie a nota de liquidação ou confira na corretora.
      </p>
      {items.length === 0 ? (
        <p className="text-sm">Nada em aberto nas notas enviadas.</p>
      ) : (
        <ul className="divide-line divide-y">
          {items.map((item) => (
            <li key={item.id} className="flex flex-wrap justify-between gap-x-4 gap-y-1 py-2">
              <span className="font-semibold">
                {item.ticker}{" "}
                <span className="font-normal tabular-nums">
                  {formatQuantity(String(item.quantity_open), hidden)} ações
                </span>
              </span>
              <span className="text-sm">
                {item.lender ? "você emprestou" : "você pegou emprestado"} ·{" "}
                {item.due_on < today ? "venceu em " : "vence em "}
                {formatDate(item.due_on)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Year({ total, hidden }: { total: LendingYear; hidden: boolean }) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <section aria-labelledby={`ano-${total.year}`} className={CARD}>
      <h2 id={`ano-${total.year}`} className={TITLE}>
        Rendimento em {total.year}
      </h2>
      <StatRow
        stats={[
          { label: "Remuneração", value: money(total.gross) },
          { label: "Imposto retido na fonte", value: money(total.withheld) },
          { label: "Líquido", value: money(total.net) },
          { label: "Liquidações", value: String(total.count) },
        ]}
      />
    </section>
  );
}

function Settlement({
  item,
  hidden,
  onDelete,
  onDeleteNote,
}: {
  item: LendingSettlement;
  hidden: boolean;
  onDelete: () => void;
  onDeleteNote: () => void;
}) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <li className="flex flex-col gap-1 py-3 text-sm">
      <p className="flex flex-wrap justify-between gap-x-4">
        <span className="font-semibold">
          {item.ticker} · {item.lender ? "você emprestou" : "você pegou emprestado"}
        </span>
        <span className="tabular-nums">líquido {money(item.net)}</span>
      </p>
      <p className="text-muted">
        Liquidado em {formatDate(item.settled_on)}:{" "}
        {formatQuantity(String(item.quantity_settled), hidden)} de{" "}
        {formatQuantity(String(item.quantity_original), hidden)} ações · taxa{" "}
        {item.rate.replace(".", ",")}% · remuneração {money(item.gross)} · imposto retido{" "}
        {money(item.withheld.replace("-", ""))}
      </p>
      <p className="flex flex-wrap gap-x-4">
        <span className="text-muted">
          Aberto em {formatDate(item.opened_on)}, vencimento {formatDate(item.due_on)}, nota{" "}
          {item.note_number}
        </span>
        <button
          type="button"
          onClick={onDelete}
          className="text-brand -my-2 min-h-11 py-2 font-medium underline-offset-4 hover:underline"
        >
          Apagar
          <span className="sr-only">
            {" "}
            o contrato de {item.ticker} de {formatDate(item.settled_on)}
          </span>
        </button>
        <button
          type="button"
          onClick={onDeleteNote}
          className="text-brand -my-2 min-h-11 py-2 font-medium underline-offset-4 hover:underline"
        >
          Apagar a nota {item.note_number} inteira
        </button>
      </p>
    </li>
  );
}
