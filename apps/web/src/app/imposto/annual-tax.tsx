"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { TermHint } from "@/components/term-hint";
import { CopyButton } from "@/components/copy-button";
import { SignedMoney } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { Irpf, IrpfIncomeGroup, IrpfLending, IrpfPending } from "@/lib/api";
import { compareDecimal } from "@/lib/analysis";
import { CLASS_LABEL } from "@/lib/classes";
import { formatDate, formatMoney, formatQuantity } from "@/lib/format";
import { monthTitle } from "@/lib/tax";
import { whenFree } from "@/lib/when-free";

import { AccountantPackage } from "./accountant-package";
import { AssetsCard } from "./asset-sheet";
import { CheckTag, CostGapNotice } from "./cost-gap-notice";
import { IrpfChecklistCard } from "./irpf-checklist-card";
import { IrpfSheetsCard } from "./irpf-sheets-card";
import { HighIncomeNote } from "./high-income-note";
import { CARD } from "@/components/ui";

const money = (value: string, hidden: boolean) => formatMoney(value, "BRL", hidden);
/** Valor como o programa da Receita pede ("1234,56", sem separador de milhar). */
const typed = (value: string) => value.replace(".", ",");

/** O que vai para a declaração do ano: Bens e Direitos, rendimentos e renda variável. */
export function AnnualTaxPanel({
  hidden,
  onTab,
}: {
  hidden: boolean;
  /** Abre outra aba do Imposto (a lista do que falta aponta para elas). */
  onTab: (tab: "monthly" | "foreign") => void;
}) {
  const [year, setYear] = useState<number | null>(null);
  // Aberta direto pelo link, a apuração do mês ainda roda: espera a vez.
  const load = useCallback(() => whenFree(() => api.getIrpf(year)), [year]);
  const irpf = useResource(load);

  if (irpf.state.kind === "loading") {
    return (
      <div role="status" aria-busy="true" className="flex flex-col gap-6">
        <span className="sr-only">Carregando a declaração…</span>
        <div className="bg-surface h-64 animate-pulse rounded-2xl" />
        <div className="bg-surface h-48 animate-pulse rounded-2xl" />
      </div>
    );
  }
  if (irpf.state.kind === "error") {
    return <LoadError message={irpf.state.message} onRetry={irpf.reload} />;
  }
  const data = irpf.state.data;
  const switching = year !== null && year !== data.year;
  return (
    <div className="flex flex-col gap-6" aria-busy={switching}>
      {switching && (
        <p role="status" className="text-muted text-sm">
          Carregando {year}…
        </p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted text-sm">
          Ano-calendário {data.year} <TermHint term="Ano-calendário" />: declaração entregue em{" "}
          {data.year + 1}. Bens de bolsa vão pelo custo de aquisição, nunca pelo valor de mercado.
        </p>
        <div role="group" aria-label="Ano-calendário" className="flex flex-wrap gap-2">
          {data.years.map((y) => (
            <button
              key={y}
              type="button"
              aria-pressed={y === data.year}
              onClick={() => setYear(y)}
              className={`focus-visible:outline-brand rounded-full border px-3 py-1.5 text-sm focus-visible:outline-2 ${
                y === data.year
                  ? "bg-accent text-on-accent border-transparent font-semibold"
                  : "border-line text-muted hover:text-ink"
              }`}
            >
              {y}
            </button>
          ))}
        </div>
      </div>
      {!data.codes_confirmed && (
        <p className="bg-warn-bg text-warn-ink rounded-2xl p-4 text-sm">
          A tabela de códigos do programa de {data.year + 1} ainda não foi conferida aqui
          {data.income.dividends.code === null
            ? ": os códigos ficam em branco."
            : ": os códigos mostrados são os da última tabela conferida."}{" "}
          Confira cada código no programa da Receita.
        </p>
      )}
      <CostGapNotice gaps={data.cost_gaps} year={data.year} />
      <IrpfChecklistCard irpf={data} onTab={onTab} />
      <IrpfSheetsCard irpf={data} hidden={hidden} />
      <AssetsCard data={data} hidden={hidden} />
      {data.pending.length > 0 && (
        <PendingCard pending={data.pending} year={data.year} hidden={hidden} />
      )}
      <IncomeCard data={data} hidden={hidden} />
      <VariableIncomeCard data={data} hidden={hidden} />
      <AccountantPackage irpf={data} hidden={hidden} />
      <p className="text-sm">
        <Link
          href="/imposto/comprovantes"
          className="text-brand font-medium underline underline-offset-4"
        >
          Comprovantes do ano
        </Link>{" "}
        de saúde, educação e previdência, num zip só.
      </p>
      <details className="text-muted text-xs">
        <summary className="cursor-pointer font-semibold">Fontes dos códigos</summary>
        <ul className="mt-2 flex flex-col gap-1">
          {data.sources.map((source) => (
            <li key={source.citation}>
              <a
                href={source.url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-brand underline-offset-4 hover:underline"
              >
                {source.citation}
              </a>
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}

export function PendingCard({
  pending,
  year,
  hidden,
}: {
  pending: IrpfPending[];
  year: number;
  hidden: boolean;
}) {
  return (
    <section aria-labelledby="conferir" className={CARD}>
      <h2 id="conferir" className="font-display text-lg font-semibold">
        Para declarar conferindo o valor
      </h2>
      <ul className="flex flex-col gap-3 text-sm">
        {pending.map((item, index) => (
          <li key={`${item.name}-${index}`} className="flex flex-col gap-1">
            <p className="font-semibold">
              {item.name}{" "}
              <span className="text-muted font-normal">{CLASS_LABEL[item.asset_class]}</span>
              {item.cost_pending && <CheckTag />}
            </p>
            {item.code_hint && <p>Código provável: {item.code_hint}</p>}
            {item.cost && item.quantity && (
              <p className="tabular-nums">
                {formatQuantity(item.quantity, hidden)} ·{" "}
                {formatMoney(item.cost, item.currency, hidden)} de custo
              </p>
            )}
            {item.invested !== null && item.invested_before !== null && (
              <dl className="grid gap-2 sm:grid-cols-2">
                {(
                  [
                    [`Valor aplicado em 31/12/${year - 1}`, item.invested_before],
                    [`Valor aplicado em 31/12/${year}`, item.invested],
                  ] as const
                ).map(([label, value]) => (
                  <div key={label} className="flex flex-col gap-1">
                    <dt className="text-muted">{label}</dt>
                    <dd className="flex items-center gap-2 font-semibold tabular-nums">
                      {formatMoney(value, item.currency, hidden)}
                      <CopyButton
                        text={typed(value)}
                        label={`Copiar ${label.toLowerCase()} de ${item.name}`}
                        hidden={hidden}
                      />
                    </dd>
                  </div>
                ))}
              </dl>
            )}
            {item.receivable !== null && (
              <dl className="flex flex-col gap-1">
                <dt className="text-muted">A receber em 31/12/{year}</dt>
                <dd className="flex items-center gap-2 font-semibold tabular-nums">
                  {formatMoney(item.receivable, item.currency, hidden)}
                  <CopyButton
                    text={typed(item.receivable)}
                    label={`Copiar valor a receber em 31/12/${year} de ${item.name}`}
                    hidden={hidden}
                  />
                </dd>
              </dl>
            )}
            <p className="text-muted">{item.reason}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** JCP com crédito e pagamento em anos diferentes (dúvida 18, caso jcp-002). */
export function JcpMovedNote({ data, hidden }: { data: Irpf; hidden: boolean }) {
  return (
    <div className="border-line flex flex-col gap-2 border-t pt-3 text-sm">
      <h3 className="font-semibold">JCP em ano diferente do pagamento</h3>
      <ul className="flex flex-col gap-1">
        {data.jcp_moved.map((item, index) => (
          <li key={`${item.ticker}-${item.pay_date}-${index}`}>
            <strong>{item.ticker}</strong>: {formatMoney(item.amount, "BRL", hidden)} pago em{" "}
            {formatDate(item.pay_date)}, aprovado em {formatDate(item.credit_date)}. Entra em{" "}
            {item.credit_date.slice(0, 4)}
            {Number(item.credit_date.slice(0, 4)) === data.year ? "" : ", não neste ano"}.
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Remuneração do aluguel de ações de quem emprestou (dúvida 23, caso aluguel-001). */
export function LendingIncome({ lending, hidden }: { lending: IrpfLending; hidden: boolean }) {
  return (
    <div className="border-line flex flex-col gap-2 rounded-xl border p-4 text-sm">
      <p className="text-muted text-xs">Tributação exclusiva</p>
      <p className="font-semibold">Aluguel de ações (você emprestou)</p>
      <p className="flex items-center gap-2 tabular-nums">
        {money(lending.net, hidden)}
        <CopyButton
          text={typed(lending.net)}
          label="Copiar o líquido do aluguel de ações"
          hidden={hidden}
        />
      </p>
      <p className="text-muted text-xs tabular-nums">
        {lending.settlements} {lending.settlements === 1 ? "liquidação" : "liquidações"}:{" "}
        {money(lending.gross, hidden)} de remuneração. O líquido já desconta{" "}
        {money(lending.withheld, hidden)} de imposto retido e as taxas da nota.
      </p>
      <p className="text-muted text-xs">{lending.reason}</p>
    </div>
  );
}

function IncomeCard({ data, hidden }: { data: Irpf; hidden: boolean }) {
  const { income } = data;
  return (
    <section aria-labelledby="rendimentos" className={CARD}>
      <h2 id="rendimentos" className="font-display text-lg font-semibold">
        Rendimentos
      </h2>
      <div className="grid gap-4 lg:grid-cols-2">
        <IncomeGroup title="Isentos e não tributáveis" group={income.dividends} hidden={hidden} />
        <IncomeGroup
          title="Isentos e não tributáveis"
          group={income.fii_income}
          hidden={hidden}
          note="Isento quando o fundo cumpre as condições da lei; confira no informe de rendimentos do fundo."
        />
        <div className="border-line flex flex-col gap-2 rounded-xl border p-4 text-sm">
          <p className="text-muted text-xs">Isentos e não tributáveis</p>
          <p className="font-semibold">
            {income.exempt_stock_gains.code ? `${income.exempt_stock_gains.code} · ` : ""}
            {income.exempt_stock_gains.label ?? "Lucro isento na venda de ações"}
          </p>
          <p className="flex items-center gap-2 tabular-nums">
            {money(income.exempt_stock_gains.amount, hidden)}
            <CopyButton
              text={typed(income.exempt_stock_gains.amount)}
              label="Copiar lucro isento das ações"
              hidden={hidden}
            />
            {income.exempt_stock_gains.uncertain && <CheckTag />}
          </p>
          <p className="text-muted text-xs">
            Soma dos meses em que as vendas de ações ficaram dentro do limite (aba Mensal).
          </p>
        </div>
        <IncomeGroup title="Isentos e não tributáveis" group={income.bonus} hidden={hidden} />
        <IncomeGroup
          title="Tributação exclusiva"
          group={income.jcp}
          hidden={hidden}
          note="Valor como você registrou (o extrato da B3 traz o líquido), pelo ano do crédito: a data de aprovação do anúncio da B3, guardada quando você busca proventos na B3. Sem essa data (lançado à mão sem busca), vai pelo ano do pagamento: confira no informe de rendimentos. Estimados do anúncio da B3 ficam em Fora destas linhas."
        />
        {data.lending && <LendingIncome lending={data.lending} hidden={hidden} />}
      </div>
      {data.jcp_moved.length > 0 && <JcpMovedNote data={data} hidden={hidden} />}
      <HighIncomeNote data={data.high_income} hidden={hidden} />
      {data.other_income.length > 0 && (
        <div className="border-line flex flex-col gap-2 border-t pt-3 text-sm">
          <p className="font-semibold">Fora destas linhas</p>
          <ul className="flex flex-col gap-1">
            {data.other_income.map((item, index) => (
              <li key={`${item.ticker}-${index}`} className="flex flex-wrap justify-between gap-2">
                <span>
                  {item.ticker} <span className="text-muted text-xs">{item.reason}</span>
                </span>
                <span className="tabular-nums">
                  {formatMoney(item.amount, item.currency, hidden)}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function IncomeGroup({
  title,
  group,
  hidden,
  note,
}: {
  title: string;
  group: IrpfIncomeGroup;
  hidden: boolean;
  note?: string;
}) {
  return (
    <div className="border-line flex flex-col gap-2 rounded-xl border p-4 text-sm">
      <p className="text-muted text-xs">{title}</p>
      <p className="font-semibold">
        {group.code ? `${group.code} · ` : ""}
        {group.label ?? "Código: confira no programa"}
      </p>
      {group.items.length === 0 ? (
        <p className="text-muted">Nada no ano.</p>
      ) : (
        <>
          <p className="flex justify-between font-semibold">
            <span>Total</span>
            <span className="tabular-nums">{money(group.total, hidden)}</span>
          </p>
          <details open={group.items.length <= 3}>
            <summary className="text-brand focus-visible:outline-brand cursor-pointer rounded py-1 font-semibold focus-visible:outline-2">
              Por ativo ({group.items.length})
            </summary>
            <ul className="flex flex-col gap-1">
              {group.items.map((item) => (
                <li key={item.ticker} className="flex items-center justify-between gap-2">
                  <span>{item.ticker}</span>
                  <span className="flex items-center gap-2 tabular-nums">
                    {money(item.amount, hidden)}
                    <CopyButton
                      text={typed(item.amount)}
                      label={`Copiar valor de ${item.ticker}`}
                      hidden={hidden}
                    />
                  </span>
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
      {note && <p className="text-muted text-xs">{note}</p>}
    </div>
  );
}

function VariableIncomeCard({ data, hidden }: { data: Irpf; hidden: boolean }) {
  return (
    <section aria-labelledby="renda-variavel" className={CARD}>
      <h2 id="renda-variavel" className="font-display text-lg font-semibold">
        Renda variável
      </h2>
      {data.months.length === 0 ? (
        <p className="text-muted text-sm">Nenhuma venda tributável no ano.</p>
      ) : (
        <div
          role="region"
          tabIndex={0}
          aria-label="Resultado mês a mês"
          className="focus-visible:outline-brand relative overflow-x-auto rounded-md focus-visible:outline-2"
        >
          <table className="w-full min-w-[36rem] text-left text-sm">
            <caption className="sr-only">Resultado de cada mês com venda em {data.year}</caption>
            <thead className="text-muted text-xs">
              <tr>
                <th scope="col" className="py-1 pr-3 font-medium">
                  Mês
                </th>
                <th scope="col" className="py-1 pr-3 text-right font-medium">
                  Ações, ETF e BDR
                </th>
                <th scope="col" className="py-1 pr-3 text-right font-medium">
                  FII
                </th>
                <th scope="col" className="py-1 pr-3 text-right font-medium">
                  IR devido
                </th>
                <th scope="col" className="py-1 pr-3 text-right font-medium">
                  IRRF <TermHint term="IRRF" />
                </th>
                <th scope="col" className="py-1 text-right font-medium">
                  DARF <TermHint term="DARF" />
                </th>
              </tr>
            </thead>
            <tbody>
              {data.months.map((m) => {
                const common = m.pools.find((p) => p.pool === "comum");
                const fii = m.pools.find((p) => p.pool === "fii");
                return (
                  <tr key={m.month} className="border-line border-t">
                    <th scope="row" className="py-1.5 pr-3 font-normal">
                      {monthTitle(m.month)}
                      {m.uncertain && <CheckTag />}
                    </th>
                    <td className="py-1.5 pr-3 text-right">
                      <SignedMoney
                        amount={common?.result ?? "0.00"}
                        currency="BRL"
                        hidden={hidden}
                      />
                    </td>
                    <td className="py-1.5 pr-3 text-right">
                      <SignedMoney amount={fii?.result ?? "0.00"} currency="BRL" hidden={hidden} />
                    </td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">
                      {money(m.tax_due, hidden)}
                    </td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">
                      {money(m.withholding, hidden)}
                    </td>
                    <td className="py-1.5 text-right tabular-nums">{money(m.darf, hidden)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <dl className="grid gap-3 text-sm sm:grid-cols-3">
        <Summary
          label="Prejuízo a compensar: ações, ETF e BDR"
          value={data.losses_end.comum}
          hidden={hidden}
          check={data.doubtful_losses.includes("comum")}
        />
        <Summary
          label="Prejuízo a compensar: FII"
          value={data.losses_end.fii}
          hidden={hidden}
          check={data.doubtful_losses.includes("fii")}
        />
        {compareDecimal(data.losses_end.day_trade ?? "0", "0") > 0 && (
          <Summary
            label="Prejuízo a compensar: day trade"
            value={data.losses_end.day_trade ?? "0.00"}
            hidden={hidden}
            check={data.doubtful_losses.includes("day_trade")}
          />
        )}
        <Summary label="IRRF que sobrou no ano" value={data.withholding_left_end} hidden={hidden} />
      </dl>
      <p className="text-muted text-xs">
        Lance cada mês no demonstrativo de Renda Variável do programa; ele calcula a compensação. O
        prejuízo de anos anteriores não passa sozinho para janeiro: informe-o no demonstrativo.
        {compareDecimal(data.withholding_left_end, "0") > 0 &&
          " O IRRF que sobrou é abatido na declaração."}
      </p>
    </section>
  );
}

function Summary({
  label,
  value,
  hidden,
  check = false,
}: {
  label: string;
  value: string;
  hidden: boolean;
  check?: boolean;
}) {
  return (
    <div className="bg-mist/60 flex flex-col gap-1 rounded-xl p-3">
      <dt className="text-muted text-xs">{label}</dt>
      <dd className="font-semibold tabular-nums">
        {money(value, hidden)}
        {check && <CheckTag />}
      </dd>
    </div>
  );
}
