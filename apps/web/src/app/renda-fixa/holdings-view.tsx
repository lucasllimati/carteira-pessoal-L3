"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { SignedMoney } from "@/components/finance";
import { HoldingDetail } from "@/components/holding-detail";
import { HoldingForm } from "@/components/holding-form";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { usePortfolio } from "@/components/portfolio-provider";
import { BalanceUpdateForm } from "@/components/balance-update-form";
import { StaleBalances } from "@/components/stale-balances";
import { Story } from "@/components/story";
import { PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import { TableDownload } from "@/components/table-download";
import { HOLDING_COLUMNS } from "@/lib/screen-tables";
import * as api from "@/lib/api";
import type { Holding } from "@/lib/api";
import { type Classed, classKey, classNameOf } from "@/lib/class-key";
import { holdingClasses } from "@/lib/classes";
import type { CurrencyCode } from "@/lib/format";
import { sumMoney } from "@/lib/decimal";
import { todayIso } from "@/lib/forms";
import { balanceDates, netToday } from "@/lib/holdings";
import { fixedIncomeStory } from "@/lib/screen-stories";
import { formatDate, formatMoney, formatPercent } from "@/lib/format";

import { BoxesCard } from "./boxes-card";
import { FgcCard } from "./fgc-card";
import { FixedOverview } from "./fixed-overview";
import { MaturedCard } from "./matured-card";
import { MaturityCard } from "./maturity-card";
import { PensionCard } from "./pension-card";
import { RedeemCard } from "./redeem-card";
import { BTN_ACCENT, BTN_PANEL, TILE } from "@/components/ui";

const CURRENCIES: CurrencyCode[] = ["BRL", "USD"];

export function HoldingsView() {
  const { hidden, quotes, refresh } = usePortfolio();
  const holdings = useResource(api.listHoldings);
  const [creating, setCreating] = useState(false);
  const [filling, setFilling] = useState(false);
  const [selected, setSelected] = useState<Holding | null>(null);

  // Atalho do "+" do celular (?novo=1).
  const params = useSearchParams();
  const router = useRouter();
  useEffect(() => {
    if (params.get("novo") === "1") {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- reage à URL
      setCreating(true);
      router.replace("/renda-fixa", { scroll: false });
    }
    // Vindo de Pendências: abre direto a conferência dos saldos parados.
    if (params.get("saldos") === "1") {
      setFilling(true);
      router.replace("/renda-fixa", { scroll: false });
    }
  }, [params, router]);

  async function changed() {
    await Promise.all([holdings.reload(), refresh()]);
  }

  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Renda fixa e outros</h1>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted">
          CDB, Tesouro, fundos, previdência, cripto e saldo em conta, acompanhados pelo valor.
          Atualize o saldo de vez em quando: a diferença é o rendimento. Os da{" "}
          <Link
            href="/reserva"
            className="text-brand font-medium underline-offset-4 hover:underline"
          >
            reserva de emergência
          </Link>{" "}
          ficam fora do patrimônio.
        </p>
        <button type="button" onClick={() => setCreating(true)} className={PRIMARY}>
          Novo investimento
        </button>
      </div>

      {holdings.state.kind === "loading" && (
        <div role="status" className="flex flex-col gap-3">
          <span className="sr-only">Carregando os investimentos…</span>
          {[0, 1, 2].map((i) => (
            <div key={i} className="bg-surface h-20 animate-pulse rounded-2xl" />
          ))}
        </div>
      )}
      {holdings.state.kind === "error" && (
        <LoadError message={holdings.state.message} onRetry={holdings.reload} />
      )}
      {holdings.state.kind === "ready" &&
        (holdings.state.data.length === 0 ? (
          <>
            <EmptyHoldings onCreate={() => setCreating(true)} />
            <BoxesCard holdings={[]} hidden={hidden} onChanged={changed} onDetail={setSelected} />
          </>
        ) : (
          <>
            <Story text={fixedIncomeStory(holdings.state.data, todayIso(), hidden)} />
            <MaturedCard
              holdings={holdings.state.data}
              hidden={hidden}
              onOpen={setSelected}
              onChanged={changed}
            />
            <StaleBalances
              holdings={holdings.state.data}
              onOpen={setSelected}
              onFill={hidden ? undefined : () => setFilling(true)}
            />
            <FixedOverview holdings={holdings.state.data} hidden={hidden} onOpen={setSelected} />
            <BoxesCard
              holdings={holdings.state.data}
              hidden={hidden}
              onChanged={changed}
              onDetail={setSelected}
            />
            <div className="flex justify-end">
              <TableDownload
                hidden={hidden}
                screen="renda-fixa"
                what="os investimentos"
                columns={HOLDING_COLUMNS}
                rows={holdings.state.data}
              />
            </div>
            <HoldingsList holdings={holdings.state.data} hidden={hidden} onOpen={setSelected} />
            <MaturityCard holdings={holdings.state.data} hidden={hidden} />
            <RedeemCard holdings={holdings.state.data} hidden={hidden} />
            <PensionCard holdings={holdings.state.data} hidden={hidden} />
            <FgcCard holdings={holdings.state.data} hidden={hidden} />
          </>
        ))}

      <Modal
        open={filling && !hidden}
        onClose={() => setFilling(false)}
        title="Atualizar os saldos"
      >
        {filling && !hidden && (
          <BalanceUpdateForm
            quotes={quotes}
            onSaved={async () => {
              await changed();
              setFilling(false);
            }}
          />
        )}
      </Modal>
      <Modal large open={creating} onClose={() => setCreating(false)} title="Novo investimento">
        <HoldingForm
          onSaved={async () => {
            setCreating(false);
            await changed();
          }}
        />
      </Modal>
      <Modal
        large
        open={selected !== null}
        onClose={() => setSelected(null)}
        title={selected?.name ?? "Investimento"}
      >
        {selected && (
          <HoldingDetail
            holdingId={selected.id}
            hidden={hidden}
            onChanged={changed}
            onDeleted={async () => {
              setSelected(null);
              await changed();
            }}
          />
        )}
      </Modal>
    </div>
  );
}

function EmptyHoldings({ onCreate }: { onCreate: () => void }) {
  return (
    <section className="bg-panel text-on-panel rounded-[28px] px-6 py-10 sm:px-10">
      <h2 className="font-display text-3xl font-semibold text-pretty">
        Tudo o que não tem código na bolsa, num lugar só
      </h2>
      <ul className="text-on-panel-muted mt-4 flex list-disc flex-col gap-1.5 pl-5">
        <li>
          CDB, LCI, LCA, Tesouro Direto, fundos, previdência, cripto e o saldo parado no banco.
        </li>
        <li>
          Cadastre com o valor aplicado e, uma vez por mês, informe o saldo: o app calcula quanto
          rendeu.
        </li>
        <li>CDBs e Tesouro do extrato de Movimentação da B3 entram sozinhos em Importar.</li>
      </ul>
      <div className="mt-6 flex flex-wrap gap-3">
        <button type="button" onClick={onCreate} className={BTN_ACCENT}>
          Cadastrar investimento
        </button>
        <Link href="/importar" className={BTN_PANEL}>
          Importar extrato da B3
        </Link>
      </div>
    </section>
  );
}

function HoldingsList({
  holdings,
  hidden,
  onOpen,
}: {
  holdings: Holding[];
  hidden: boolean;
  onOpen: (holding: Holding) => void;
}) {
  const open = holdings.filter((h) => !h.closed);
  const closed = holdings.filter((h) => h.closed);
  return (
    <div className="flex flex-col gap-8">
      {CURRENCIES.map((currency) => {
        const items = open.filter((h) => h.currency === currency);
        if (items.length === 0) return null;
        return (
          <CurrencyGroup
            key={currency}
            currency={currency}
            holdings={items}
            hidden={hidden}
            onOpen={onOpen}
          />
        );
      })}
      {closed.length > 0 && (
        <details className="bg-surface rounded-2xl p-5 sm:p-6">
          <summary className="cursor-pointer font-semibold">Encerrados ({closed.length})</summary>
          <ul className="divide-line mt-3 divide-y">
            {closed.map((holding) => (
              <HoldingRow key={holding.id} holding={holding} hidden={hidden} onOpen={onOpen} />
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function CurrencyGroup({
  currency,
  holdings,
  hidden,
  onOpen,
}: {
  currency: CurrencyCode;
  holdings: Holding[];
  hidden: boolean;
  onOpen: (holding: Holding) => void;
}) {
  const outside = holdings.filter((h) => !h.is_emergency_reserve);
  const reserve = holdings.filter((h) => h.is_emergency_reserve);
  const sum = (items: Holding[], key: "current_value" | "yield_amount") =>
    sumMoney(items.map((h) => h[key]));
  const order = holdingClasses(currency);
  // Na ordem das classes-base; a criada pela pessoa vem depois da base dela, por nome.
  const byKey = new Map<string, Classed>(holdings.map((h) => [classKey(h), h]));
  const classes = [...byKey.values()].sort(
    (a, b) =>
      order.indexOf(a.asset_class) - order.indexOf(b.asset_class) ||
      Number(!!a.custom_class) - Number(!!b.custom_class) ||
      classNameOf(a).localeCompare(classNameOf(b), "pt-BR"),
  );
  const id = `investimentos-${currency}`;
  const dates = balanceDates(outside);
  const net = netToday(outside);

  return (
    <section aria-labelledby={id} className="flex flex-col gap-4">
      <h2 id={id} className="sr-only">
        Investimentos em {currency === "BRL" ? "reais" : "dólares"}
      </h2>
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        <div className="bg-panel text-on-panel col-span-2 flex flex-col gap-1 rounded-2xl p-4 sm:p-5 lg:col-span-1">
          <dt className="text-on-panel-muted text-sm">No patrimônio</dt>
          <dd className="font-display text-2xl font-semibold tabular-nums">
            {formatMoney(sum(outside, "current_value"), currency, hidden)}
          </dd>
          {dates && <dd className="text-on-panel-muted text-xs">{dates}</dd>}
        </div>
        <div className={TILE}>
          {/* Só o que está no patrimônio: a reserva mostra o rendimento dela ao lado. */}
          <dt className="text-muted text-sm">Rendimento no patrimônio</dt>
          <dd className="font-display text-lg font-semibold tabular-nums sm:text-2xl">
            <SignedMoney
              amount={sum(outside, "yield_amount")}
              currency={currency}
              hidden={hidden}
            />
          </dd>
        </div>
        <div className={TILE}>
          <dt className="text-muted text-sm">Na reserva</dt>
          <dd className="font-display text-lg font-semibold tabular-nums sm:text-2xl">
            {formatMoney(sum(reserve, "current_value"), currency, hidden)}
          </dd>
          {reserve.length > 0 && (
            <dd className="text-muted text-xs">
              rendeu{" "}
              <SignedMoney
                amount={sum(reserve, "yield_amount")}
                currency={currency}
                hidden={hidden}
              />
            </dd>
          )}
        </div>
      </dl>
      {net && (
        <p className="text-muted text-sm">
          Se resgatasse hoje, pela curva da taxa, já sem IOF e IR:{" "}
          <strong className="text-ink tabular-nums">
            {formatMoney(net.net, currency, hidden)}
          </strong>
          , contra {formatMoney(net.informed, currency, hidden)} de saldo informado.{" "}
          {net.covered < net.total &&
            `Conta ${net.covered} de ${net.total} investimentos: os outros não têm taxa ou tributação no cadastro. `}
          É uma estimativa.
        </p>
      )}
      {classes.map((of) => (
        <ClassBlock
          key={classKey(of)}
          name={classNameOf(of)}
          holdings={holdings.filter((h) => classKey(h) === classKey(of))}
          hidden={hidden}
          onOpen={onOpen}
        />
      ))}
    </section>
  );
}

function ClassBlock({
  name,
  holdings,
  hidden,
  onOpen,
}: {
  name: string;
  holdings: Holding[];
  hidden: boolean;
  onOpen: (holding: Holding) => void;
}) {
  return (
    <div className="flex flex-col gap-2">
      <h3 className="text-muted text-sm font-semibold">{name}</h3>
      <ul className="bg-surface divide-line divide-y overflow-hidden rounded-2xl">
        {holdings.map((holding) => (
          <HoldingRow key={holding.id} holding={holding} hidden={hidden} onOpen={onOpen} />
        ))}
      </ul>
    </div>
  );
}

function HoldingRow({
  holding,
  hidden,
  onOpen,
}: {
  holding: Holding;
  hidden: boolean;
  onOpen: (holding: Holding) => void;
}) {
  return (
    <li>
      <button
        type="button"
        onClick={() => onOpen(holding)}
        className="hover:bg-mist/60 focus-visible:outline-brand flex w-full flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-3.5 text-left focus-visible:outline-2 focus-visible:-outline-offset-2"
      >
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-2">
            <span className="line-clamp-2 font-semibold break-words">{holding.name}</span>
            {holding.is_emergency_reserve && (
              <span className="bg-accent/20 text-accent-ink rounded-full px-2 py-0.5 text-xs font-semibold">
                Reserva
              </span>
            )}
          </span>
          <span className="text-muted block text-xs">
            {holding.institution ? `${holding.institution} · ` : ""}
            {holding.rate_label ? `${holding.rate_label} · ` : ""}
            {holding.maturity_date ? `vence em ${formatDate(holding.maturity_date)} · ` : ""}
            {holding.as_of
              ? `saldo de ${formatDate(holding.as_of)}`
              : holding.closed
                ? "encerrado"
                : "sem saldo informado"}
          </span>
        </span>
        <span className="flex flex-col items-end">
          <span className="font-semibold tabular-nums">
            {formatMoney(holding.current_value, holding.currency, hidden)}
          </span>
          {holding.as_of || holding.closed ? (
            <span className="flex items-baseline gap-1.5 text-xs">
              <SignedMoney
                amount={holding.yield_amount}
                currency={holding.currency}
                hidden={hidden}
              />
              {holding.yield_pct !== null && (
                <span className="text-muted tabular-nums">
                  {formatPercent(holding.yield_pct, hidden)}
                </span>
              )}
            </span>
          ) : (
            <span className="text-muted text-xs">atualize o saldo</span>
          )}
        </span>
      </button>
    </li>
  );
}
