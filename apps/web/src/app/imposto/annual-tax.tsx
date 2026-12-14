"use client";

import { useCallback, useState } from "react";

import { TermHint } from "@/components/term-hint";
import { CopyButton } from "@/components/copy-button";
import { SignedMoney } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { Irpf, IrpfIncomeGroup } from "@/lib/api";
import { compareDecimal } from "@/lib/analysis";
import { CLASS_LABEL } from "@/lib/classes";
import { formatMoney, formatQuantity } from "@/lib/format";
import { monthTitle } from "@/lib/tax";

import { AccountantPackage } from "./accountant-package";
import { CARD } from "@/components/ui";

const money = (value: string, hidden: boolean) => formatMoney(value, "BRL", hidden);
/** Valor como o programa da Receita pede ("1234,56", sem separador de milhar). */
const typed = (value: string) => value.replace(".", ",");

/** O que vai para a declaração do ano: Bens e Direitos, rendimentos e renda variável. */
export function AnnualTaxPanel({ hidden }: { hidden: boolean }) {
  const [year, setYear] = useState<number | null>(null);
  const load = useCallback(() => api.getIrpf(year), [year]);
  const irpf = useResource(load);

  if (irpf.state.kind === "loading") {
    return (
      <div
        role="status"
        aria-busy="true"
        aria-label="Carregando a declaração"
        className="flex flex-col gap-6"
      >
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
        <p className="text-muted max-w-prose text-sm">
          Ano-calendário {data.year}: declaração entregue em {data.year + 1}. Bens de bolsa vão pelo
          custo de aquisição, nunca pelo valor de mercado.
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
      <AssetsCard data={data} hidden={hidden} />
      {data.pending.length > 0 && <PendingCard data={data} hidden={hidden} />}
      <IncomeCard data={data} hidden={hidden} />
      <VariableIncomeCard data={data} hidden={hidden} />
      <AccountantPackage irpf={data} hidden={hidden} />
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

function AssetsCard({ data, hidden }: { data: Irpf; hidden: boolean }) {
  return (
    <section aria-labelledby="bens" className={CARD}>
      <h2 id="bens" className="font-display text-lg font-semibold">
        Bens e Direitos
      </h2>
      {data.assets.length === 0 ? (
        <p className="text-muted text-sm">
          Nenhuma ação, FII, ETF ou BDR em carteira em 31/12/{data.year - 1} ou 31/12/{data.year}.
        </p>
      ) : (
        <ul className="flex flex-col gap-3">
          {data.assets.map((asset) => (
            <li
              key={asset.ticker}
              className="border-line flex flex-col gap-3 rounded-xl border p-4"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <p className="font-semibold">
                  {asset.ticker}{" "}
                  <span className="text-muted text-sm font-normal">
                    {CLASS_LABEL[asset.asset_class]}
                  </span>
                </p>
                <p className="text-sm">
                  {asset.code ? (
                    <>
                      Código <strong>{asset.code}</strong>{" "}
                      <span className="text-muted">{asset.code_label}</span>
                    </>
                  ) : (
                    <span className="text-muted">Código: confira no programa</span>
                  )}
                </p>
              </div>
              <dl className="grid gap-3 text-sm sm:grid-cols-2">
                <Situation
                  label={`Situação em 31/12/${data.year - 1}`}
                  value={asset.cost_before}
                  quantity={asset.quantity_before}
                  hidden={hidden}
                />
                <Situation
                  label={`Situação em 31/12/${data.year}`}
                  value={asset.cost}
                  quantity={asset.quantity}
                  hidden={hidden}
                />
              </dl>
              <div className="bg-mist/60 flex items-start justify-between gap-3 rounded-xl p-3 text-sm">
                <p>{hidden ? "Descrição oculta." : asset.description}</p>
                <CopyButton
                  text={asset.description}
                  label={`Copiar descrição de ${asset.ticker}`}
                  hidden={hidden}
                />
              </div>
              {asset.note && <p className="text-muted text-sm">{asset.note}</p>}
              {asset.estimated && (
                <p className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
                  Há negócio deste ativo com a data de liquidação do extrato logo depois de 31/12:
                  ele pode ser de um pregão do ano. Importe o Excel de Negociação para confirmar a
                  posição.
                </p>
              )}
              {asset.cost_pending && (
                <p className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
                  Há bonificação sem custo informado: o custo está menor do que o real.
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
      <p className="text-muted text-xs">
        Acrescente a corretora e o CNPJ da empresa ou do fundo (campo próprio no programa) e marque
        &quot;negociado em bolsa&quot;. Ativo comprado e vendido dentro do ano também entra, com as
        duas situações zeradas e as datas e valores na descrição; o resultado vai para a renda
        variável.
      </p>
    </section>
  );
}

function Situation({
  label,
  value,
  quantity,
  hidden,
}: {
  label: string;
  value: string;
  quantity: string;
  hidden: boolean;
}) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-muted">{label}</dt>
      <dd className="flex items-center gap-2 font-semibold tabular-nums">
        {money(value, hidden)}
        <CopyButton text={typed(value)} label={`Copiar ${label.toLowerCase()}`} hidden={hidden} />
      </dd>
      <dd className="text-muted text-xs">{formatQuantity(quantity, hidden)} em carteira</dd>
    </div>
  );
}

function PendingCard({ data, hidden }: { data: Irpf; hidden: boolean }) {
  return (
    <section aria-labelledby="conferir" className={CARD}>
      <h2 id="conferir" className="font-display text-lg font-semibold">
        Para declarar conferindo o valor
      </h2>
      <ul className="flex flex-col gap-3 text-sm">
        {data.pending.map((item, index) => (
          <li key={`${item.name}-${index}`} className="flex flex-col gap-1">
            <p className="font-semibold">
              {item.name}{" "}
              <span className="text-muted font-normal">{CLASS_LABEL[item.asset_class]}</span>
            </p>
            {item.code_hint && <p>Código provável: {item.code_hint}</p>}
            {item.cost && item.quantity && (
              <p className="tabular-nums">
                {formatQuantity(item.quantity, hidden)} ·{" "}
                {formatMoney(item.cost, item.currency, hidden)} de custo
              </p>
            )}
            <p className="text-muted">{item.reason}</p>
          </li>
        ))}
      </ul>
    </section>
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
          note="Valor como você registrou (o extrato da B3 traz o líquido), pelo ano do pagamento. JCP creditado num ano e pago no outro entra no informe do ano do crédito: confira no informe de rendimentos. Estimados do anúncio da B3 ficam em Fora destas linhas."
        />
      </div>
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
          <li className="border-line flex justify-between border-t pt-1 font-semibold">
            <span>Total</span>
            <span className="tabular-nums">{money(group.total, hidden)}</span>
          </li>
        </ul>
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
        />
        <Summary label="Prejuízo a compensar: FII" value={data.losses_end.fii} hidden={hidden} />
        {compareDecimal(data.losses_end.day_trade ?? "0", "0") > 0 && (
          <Summary
            label="Prejuízo a compensar: day trade"
            value={data.losses_end.day_trade ?? "0.00"}
            hidden={hidden}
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

function Summary({ label, value, hidden }: { label: string; value: string; hidden: boolean }) {
  return (
    <div className="bg-mist/60 flex flex-col gap-1 rounded-xl p-3">
      <dt className="text-muted text-xs">{label}</dt>
      <dd className="font-semibold tabular-nums">{money(value, hidden)}</dd>
    </div>
  );
}
