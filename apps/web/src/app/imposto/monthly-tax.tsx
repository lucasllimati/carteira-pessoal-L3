"use client";

import Link from "next/link";
import { useState } from "react";
import { CheckTag, CostGapNotice } from "./cost-gap-notice";
import { DarfPaymentSummary, DarfPayButton } from "./darf-payment";
import { TaxStepsCard } from "./tax-steps-card";
import { POOL_LABEL, YearGrid } from "./year-grid";

import { MoneyInput } from "@/components/number-input";
import { CopyButton } from "@/components/copy-button";
import { SicalcLink } from "@/components/darf-attention";
import { SignedMoney } from "@/components/finance";
import { Modal } from "@/components/modal";
import { Story } from "@/components/story";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import { TableDownload } from "@/components/table-download";
import { TAX_COLUMNS } from "@/lib/screen-tables";
import * as api from "@/lib/api";
import type { DarfPayment, MonthlyTax, TaxLosses, TaxMonth } from "@/lib/api";
import { compareDecimal } from "@/lib/analysis";
import { doubtText } from "@/lib/cost-gaps";
import { formatDate, formatMoney, formatMonthLong } from "@/lib/format";
import { taxStory } from "@/lib/screen-stories";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";
import {
  carriedLosses,
  darfsByStatus,
  monthKey,
  monthTitle,
  taxYears,
  thermometer,
  yearSummary,
} from "@/lib/tax";
import { CARD, ROW_ACTION } from "@/components/ui";

const KIND_LABEL: Record<string, string> = {
  acao: "Ação",
  etf: "ETF",
  bdr: "BDR",
  fii: "FII",
  direito: "Direito de subscrição",
};

const money = (value: string, hidden: boolean) => formatMoney(value, "BRL", hidden);
const positive = (value: string) => compareDecimal(value, "0") > 0;

/** Apuração mensal: termômetro do mês, DARF, prejuízo a compensar e os meses do ano. */
export function MonthlyTaxPanel({
  data,
  hidden,
  onChanged,
  lossUse,
}: {
  data: MonthlyTax;
  hidden: boolean;
  onChanged: () => Promise<void>;
  /** O cartão "Prejuízo que pode ser usado", logo abaixo do prejuízo a compensar. */
  lossUse?: React.ReactNode;
}) {
  const now = new Date();
  const years = taxYears(data.months);
  const [chosenYear, setChosenYear] = useState<number | null>(null);
  const year = chosenYear !== null && years.includes(chosenYear) ? chosenYear : years[0];

  return (
    <div className="flex flex-col gap-6">
      <Story text={taxStory(data.months, data.today, hidden)} />
      <CostGapNotice gaps={data.cost_gaps} />
      <TaxStepsCard data={data} />
      <div className="grid gap-6 lg:grid-cols-12">
        {/* As duas colunas com alturas parecidas: sozinho, o termômetro sobrava vazio. */}
        <div className="flex flex-col gap-6 lg:col-span-7">
          <ThermometerCard data={data} hidden={hidden} now={now} />
          <LossesCard data={data} hidden={hidden} onChanged={onChanged} />
        </div>
        <DarfCard months={data.months} today={data.today} hidden={hidden} onChanged={onChanged} />
      </div>
      {lossUse}
      {year === undefined ? (
        <section className={CARD}>
          <h2 className="font-display text-lg font-semibold">Meses com venda</h2>
          <p className="text-muted text-sm">
            Nenhuma venda de ações, FIIs, ETFs ou BDRs no Brasil nos seus lançamentos. Quando
            houver, cada mês aparece aqui com o imposto e o DARF.
          </p>
          <Link
            href="/importar"
            className="text-brand self-start font-semibold underline-offset-4 hover:underline"
          >
            Importar lançamentos
          </Link>
        </section>
      ) : (
        <YearSection
          months={data.months}
          years={years}
          year={year}
          onYear={setChosenYear}
          hidden={hidden}
          today={data.today}
          onChanged={onChanged}
        />
      )}
      {data.payments_outside.length > 0 && (
        <PaymentsOutsideCard data={data} hidden={hidden} onChanged={onChanged} />
      )}
      {data.outside.length > 0 && <OutsideCard data={data} hidden={hidden} />}
    </div>
  );
}

function ThermometerCard({ data, hidden, now }: { data: MonthlyTax; hidden: boolean; now: Date }) {
  const key = monthKey(now);
  const gauge = thermometer(data.months, key, data.stock_exemption_limit_now);
  return (
    <section aria-labelledby="termometro" className={CARD}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="termometro" className="font-display text-lg font-semibold">
          Vendas de ações em {formatMonthLong(key)}
        </h2>
        <span className="text-muted text-sm">limite de {money(gauge.limit, hidden)} no mês</span>
      </div>
      <p className="font-display text-3xl font-semibold tabular-nums">
        {money(gauge.sales, hidden)}
      </p>
      <div
        role="progressbar"
        aria-label="Vendas de ações do mês em relação ao limite de isenção"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={hidden ? undefined : gauge.percent}
        aria-valuetext={hidden ? "oculto" : `${gauge.percent}% do limite`}
        className="bg-mist h-3 overflow-hidden rounded-full"
      >
        {!hidden && (
          <span
            className={`block h-full rounded-full ${gauge.exceeded ? "bg-loss" : "bg-accent"}`}
            style={{ width: `${gauge.percent}%` }}
          />
        )}
      </div>
      <p className="text-sm">
        {hidden ? (
          "Valores ocultos."
        ) : gauge.exceeded ? (
          <>
            <strong>Passou do limite:</strong> o lucro das ações vendidas neste mês é tributável.
          </>
        ) : (
          <>
            Ainda cabem <strong>{money(gauge.remaining, hidden)}</strong> em vendas de ações com o
            lucro isento neste mês. Conta só as vendas já lançadas até hoje,{" "}
            {formatDate(todayIso())}.
          </>
        )}
      </p>
      <p className="text-muted text-xs">
        Só ações entram no limite. Lucro com FII, ETF e BDR é tributado em qualquer valor.
      </p>
    </section>
  );
}

function DarfCard({
  months,
  today,
  hidden,
  onChanged,
}: {
  months: TaxMonth[];
  today: string;
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  const { upcoming, past } = darfsByStatus(months, today);
  const next = upcoming[0];
  const doubt = next ? doubtText(next) : null;
  return (
    <section aria-labelledby="darf" className={`${CARD} self-start lg:col-span-5`}>
      <h2 id="darf" className="font-display text-lg font-semibold">
        DARF
      </h2>
      {next ? (
        <div className="flex flex-col gap-3">
          <p className="text-muted text-sm">
            Referente a {formatMonthLong(next.month)}
            {next.estimated && <EstimateTag />}
            {next.uncertain && <CheckTag />}
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-display text-3xl font-semibold tabular-nums">
              {money(next.darf, hidden)}
            </span>
            <CopyButton
              text={next.darf.replace(".", ",")}
              label="Copiar valor do DARF"
              hidden={hidden}
            />
          </div>
          {doubt && (
            <p className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
              {doubt} Corrija antes de pagar.
            </p>
          )}
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div>
              <dt className="text-muted">Código</dt>
              <dd className="flex items-center gap-2 font-semibold">
                {next.darf_code}
                <CopyButton text={next.darf_code} label="Copiar código do DARF" />
              </dd>
            </div>
            <div>
              <dt className="text-muted">Vence em</dt>
              <dd className="font-semibold">{formatDate(next.due_date as string)}</dd>
            </div>
          </dl>
          <div className="bg-mist/60 flex flex-col gap-2 rounded-xl p-3 text-sm">
            <p>
              DARF é a guia do imposto federal. Aqui ela paga o imposto sobre o lucro das vendas na
              bolsa do mês, que a própria pessoa recolhe. O código diz à Receita que imposto é.
            </p>
            <p className="font-semibold">Como pagar</p>
            <ol className="flex list-decimal flex-col gap-1 pl-5">
              <li>
                Abra o <SicalcLink />, escolha Pessoa Física e informe CPF e data de nascimento.
              </li>
              <li>
                Em Preenchimento rápido, informe o código, o mês de referência e o valor, e clique
                em Emitir Darf.
              </li>
              <li>Pague a guia no aplicativo do banco e marque aqui &quot;Já paguei&quot;.</li>
            </ol>
          </div>
          <p className="text-muted text-xs">
            O vencimento aqui conta do mês do pregão e considera feriados nacionais e fechamentos
            bancários: fica igual ou antes do oficial. Confira a data no Sicalc.
          </p>
          <div>
            <DarfPayButton
              item={next}
              today={today}
              hidden={hidden}
              onChanged={onChanged}
              label="Já paguei"
            />
          </div>
        </div>
      ) : (
        <p className="text-muted text-sm">
          Nenhum DARF a pagar pelos seus lançamentos (os marcados como pagos não aparecem aqui).
        </p>
      )}
      {past.length > 0 && (
        <div className="border-line flex flex-col gap-2 border-t pt-3 text-sm">
          <p className="text-loss font-semibold">Venceram sem pagamento informado</p>
          <ul className="flex flex-col gap-2">
            {past.slice(0, 3).map((m) => (
              <li key={m.month} className="flex flex-wrap items-center justify-between gap-2">
                <span>
                  {formatMonthLong(m.month)}
                  {m.uncertain && <CheckTag />}
                  <span className="text-muted block text-xs tabular-nums">
                    {money(m.darf, hidden)} · venceu em {formatDate(m.due_date as string)}
                  </span>
                </span>
                <DarfPayButton
                  item={m}
                  today={today}
                  hidden={hidden}
                  onChanged={onChanged}
                  label="Já paguei"
                />
              </li>
            ))}
          </ul>
          <p className="text-muted text-xs">
            Pago com atraso tem multa e juros: o <SicalcLink /> calcula na emissão.
          </p>
        </div>
      )}
    </section>
  );
}

function EstimateTag() {
  return (
    <>
      {" "}
      <span className="bg-warn-bg text-warn-ink ml-1 rounded-full px-2 py-0.5 text-xs font-semibold">
        estimativa
      </span>
    </>
  );
}

function LossesCard({
  data,
  hidden,
  onChanged,
}: {
  data: MonthlyTax;
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const carried = carriedLosses(data.months, data.opening_losses);
  const doubtful = data.months.at(-1)?.doubtful_losses ?? [];
  return (
    <section aria-labelledby="prejuizo" className={CARD}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="prejuizo" className="font-display text-lg font-semibold">
          Prejuízo a compensar hoje
        </h2>
        <button type="button" onClick={() => setEditing(true)} className={ROW_ACTION}>
          Prejuízo de antes do app
        </button>
      </div>
      <dl className="grid gap-3 sm:grid-cols-2">
        {(["comum", "fii", "day_trade"] as const)
          .filter((pool) => pool !== "day_trade" || positive(carried.day_trade ?? "0"))
          .map((pool) => (
            <div key={pool} className="bg-mist/60 flex flex-col gap-1 rounded-xl p-4">
              <dt className="text-muted text-sm">{POOL_LABEL[pool]}</dt>
              <dd className="font-display text-2xl font-semibold tabular-nums">
                {money(carried[pool] ?? "0.00", hidden)}
                {doubtful.includes(pool) && <CheckTag />}
              </dd>
            </div>
          ))}
      </dl>
      <p className="text-muted text-xs">
        O prejuízo de ações, ETF e BDR abate só lucro desse grupo; o de FII, só lucro de FII; o de
        day trade, só lucro de day trade. Não tem prazo para acabar.
      </p>
      <Modal open={editing} onClose={() => setEditing(false)} title="Prejuízo de antes do app">
        {editing && (
          <LossesForm
            hidden={hidden}
            current={data.opening_losses}
            onSaved={async () => {
              setEditing(false);
              await onChanged();
            }}
          />
        )}
      </Modal>
    </section>
  );
}

function LossesForm({
  current,
  hidden,
  onSaved,
}: {
  current: TaxLosses;
  hidden: boolean;
  onSaved: () => Promise<void>;
}) {
  const [values, setValues] = useState({
    comum: current.comum.replace(".", ","),
    fii: current.fii.replace(".", ","),
  });
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const comum = parseDecimalInput(values.comum || "0", 2);
    const fii = parseDecimalInput(values.fii || "0", 2);
    if (comum === null || fii === null) {
      setError(`Valor inválido: ${DECIMAL_HINT}.`);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.setOpeningLosses({ comum, fii });
      await onSaved();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Não foi possível salvar.");
    } finally {
      setSaving(false);
    }
  }

  if (hidden) {
    return (
      <p className="text-sm">
        Os valores estão ocultos. Mostre os valores (botão do olho, no topo) para ver e editar o
        prejuízo.
      </p>
    );
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
      <p className="text-muted text-sm">
        O prejuízo a compensar em 31/12 do ano <strong>anterior</strong> ao seu primeiro lançamento
        no app (está no Demonstrativo de Renda Variável da declaração daquele ano). Prejuízo de
        meses que já estão no app não entra aqui: o app calcula. Deixe zero se não tinha.
      </p>
      <label className={LABEL}>
        Ações, ETF e BDR (operações comuns)
        <MoneyInput
          value={values.comum}
          onChange={(e) => setValues({ ...values, comum: e.target.value })}
          className={FIELD}
        />
      </label>
      <label className={LABEL}>
        FII e Fiagro
        <MoneyInput
          value={values.fii}
          onChange={(e) => setValues({ ...values, fii: e.target.value })}
          className={FIELD}
        />
      </label>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <button type="submit" disabled={saving} className={`${PRIMARY} self-end`}>
        {saving ? "Salvando…" : "Salvar prejuízo"}
      </button>
    </form>
  );
}

function YearSection({
  months,
  years,
  year,
  onYear,
  hidden,
  today,
  onChanged,
}: {
  months: TaxMonth[];
  years: number[];
  year: number;
  onYear: (year: number) => void;
  hidden: boolean;
  today: string;
  onChanged: () => Promise<void>;
}) {
  const summary = yearSummary(months, year);
  const mine = months.filter((m) => m.month.startsWith(`${year}-`)).reverse();
  return (
    <section aria-labelledby="meses" className={CARD}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="meses" className="font-display text-lg font-semibold">
          O ano mês a mês
        </h2>
        <div role="group" aria-label="Ano" className="flex flex-wrap gap-2">
          {years.map((y) => (
            <button
              key={y}
              type="button"
              aria-pressed={y === year}
              onClick={() => onYear(y)}
              className={`focus-visible:outline-brand rounded-full border px-3 py-1.5 text-sm focus-visible:outline-2 ${
                y === year
                  ? "bg-accent text-on-accent border-transparent font-semibold"
                  : "border-line text-muted hover:text-ink"
              }`}
            >
              {y}
            </button>
          ))}
        </div>
        <TableDownload
          hidden={hidden}
          screen={`imposto-${year}`}
          what={`os meses de ${year}`}
          columns={TAX_COLUMNS}
          rows={mine}
        />
      </div>
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi label="Vendas de ações no ano" value={money(summary.stockSales, hidden)} />
        <Kpi label="Lucro isento (ações)" value={money(summary.exemptGain, hidden)} />
        <Kpi label="IR devido" value={money(summary.taxDue, hidden)} />
        <Kpi label="DARF do ano" value={money(summary.darf, hidden)} />
      </dl>
      <YearGrid months={months} year={year} today={today} hidden={hidden} />
      <h3 className="font-semibold">Detalhe dos meses com venda</h3>
      <ul className="flex flex-col gap-3">
        {mine.map((m) => (
          <MonthItem key={m.month} item={m} hidden={hidden} today={today} onChanged={onChanged} />
        ))}
      </ul>
    </section>
  );
}

function Kpi({ label, value }: { label: string; value: string }) {
  return (
    <div className="bg-mist/60 flex flex-col gap-1 rounded-xl p-4">
      <dt className="text-muted text-sm">{label}</dt>
      <dd className="text-lg font-semibold tabular-nums">{value}</dd>
    </div>
  );
}

const STATUS_LABEL: Record<string, { text: string; className: string }> = {
  paid: { text: "pago", className: "text-gain" },
  paid_partial: { text: "pago a menor", className: "text-warn-ink" },
  overdue: { text: "vencido sem pagamento", className: "text-loss" },
  due: { text: "a pagar", className: "text-muted" },
};

function MonthItem({
  item,
  hidden,
  today,
  onChanged,
}: {
  item: TaxMonth;
  hidden: boolean;
  today: string;
  onChanged: () => Promise<void>;
}) {
  // Com os valores ocultos, a situação também some: ela diria se o mês tem DARF.
  const status = item.status && !hidden ? STATUS_LABEL[item.status] : undefined;
  const [open, setOpen] = useState(false);
  const detailsId = `mes-${item.month}`;
  const common = item.pools.find((p) => p.pool === "comum");
  const fii = item.pools.find((p) => p.pool === "fii");
  const dayTrade = item.day_trade ? item.pools.find((p) => p.pool === "day_trade") : undefined;
  const doubt = doubtText(item);
  return (
    <li id={`apuracao-${item.month}`} className="border-line scroll-mt-24 rounded-xl border">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={open ? detailsId : undefined}
        onClick={() => setOpen(!open)}
        className="hover:bg-mist/40 focus-visible:outline-brand grid w-full gap-2 rounded-xl p-4 text-left text-sm focus-visible:outline-2 sm:grid-cols-[9rem_1fr_1fr_1fr_auto] sm:items-center"
      >
        <span className="font-semibold">
          {monthTitle(item.month)}
          {item.estimated && <EstimateTag />}
          {item.uncertain && <CheckTag />}
        </span>
        <span>
          <span className="text-muted block text-xs">Vendas de ações</span>
          <span className="tabular-nums">{money(item.stock_sales, hidden)}</span>
          {item.stock_exempt && positive(common?.exempt_gain ?? "0") && (
            <span className="text-gain block text-xs">lucro isento</span>
          )}
        </span>
        <span>
          <span className="text-muted block text-xs">IR devido</span>
          <span className="tabular-nums">{money(item.tax_due, hidden)}</span>
        </span>
        <span>
          <span className="text-muted block text-xs">DARF</span>
          <span className="tabular-nums">
            {hidden
              ? money(item.darf, hidden)
              : positive(item.darf)
                ? `${money(item.darf, hidden)} · ${formatDate(item.due_date as string)}`
                : positive(item.carried_out)
                  ? "abaixo do mínimo: soma no próximo"
                  : "nada a pagar"}
          </span>
          {status && (
            <span className={`block text-xs font-semibold ${status.className}`}>{status.text}</span>
          )}
        </span>
        <span aria-hidden="true" className="text-muted justify-self-end">
          {open ? "▴" : "▾"}
        </span>
      </button>
      {open && (
        <div id={detailsId} className="border-line flex flex-col gap-4 border-t p-4 text-sm">
          {item.payment ? (
            <DarfPaymentSummary item={item} today={today} hidden={hidden} onChanged={onChanged} />
          ) : (
            positive(item.darf) && (
              <div className="flex flex-wrap items-center gap-3">
                <span className="text-muted">
                  DARF de {money(item.darf, hidden)}, código {item.darf_code}.
                </span>
                <DarfPayButton item={item} today={today} hidden={hidden} onChanged={onChanged} />
              </div>
            )
          )}
          <dl className="grid gap-3 sm:grid-cols-2">
            {[common, fii, dayTrade].map(
              (pool) =>
                pool && (
                  <div key={pool.pool} className="flex flex-col gap-1">
                    <dt className="font-semibold">
                      {POOL_LABEL[pool.pool]} ({pool.rate_pct}%)
                    </dt>
                    <dd className="text-muted">
                      Resultado tributável{" "}
                      <SignedMoney amount={pool.result} currency="BRL" hidden={hidden} />
                      {positive(pool.exempt_gain) && (
                        <> · isento {money(pool.exempt_gain, hidden)}</>
                      )}
                    </dd>
                    <dd className="text-muted">
                      Prejuízo: {money(pool.loss_before, hidden)} antes, usou{" "}
                      {money(pool.loss_used, hidden)}, fica {money(pool.loss_after, hidden)}
                    </dd>
                    <dd>
                      Base {money(pool.taxable, hidden)} → imposto {money(pool.tax, hidden)}
                    </dd>
                  </div>
                ),
            )}
          </dl>
          <p className="text-muted">
            {item.withholding_source === "estimated" && "IRRF estimado do mês "}
            {item.withholding_source === "notes" && "IRRF do mês, das notas de corretagem, "}
            {item.withholding_source === "mixed" && "IRRF do mês "}
            {money(item.withholding, hidden)}
            {item.withholding_source === "mixed" && (
              <> ({money(item.withholding_noted, hidden)} das notas, o resto estimado)</>
            )}
            {positive(item.withholding_day_trade) && (
              <> (day trade, estimado: {money(item.withholding_day_trade, hidden)})</>
            )}
            ; abatido {money(item.withholding_used, hidden)}
            {positive(item.withholding_left) && (
              <> · sobra para os próximos meses do ano {money(item.withholding_left, hidden)}</>
            )}
            .
            {positive(item.carried_in) && (
              <>
                {" "}
                DARF abaixo do mínimo somado de meses anteriores: {money(item.carried_in, hidden)}.
              </>
            )}
          </p>
          {/* relative: a legenda sr-only (absoluta) fica dentro da rolagem. */}
          <div
            role="region"
            tabIndex={0}
            aria-label={`Vendas de ${monthTitle(item.month)}`}
            className="focus-visible:outline-brand relative overflow-x-auto rounded-md focus-visible:outline-2"
          >
            <table className="w-full min-w-[32rem] text-left">
              <caption className="sr-only">Vendas de {formatMonthLong(item.month)}</caption>
              <thead className="text-muted text-xs">
                <tr>
                  <th scope="col" className="py-1 pr-3 font-medium">
                    Data
                  </th>
                  <th scope="col" className="py-1 pr-3 font-medium">
                    Ativo
                  </th>
                  <th scope="col" className="py-1 pr-3 text-right font-medium">
                    Venda
                  </th>
                  <th scope="col" className="py-1 text-right font-medium">
                    Resultado
                  </th>
                </tr>
              </thead>
              <tbody>
                {item.sales.map((sale, index) => (
                  <tr
                    key={`${sale.trade_date}-${sale.ticker}-${index}`}
                    className="border-line border-t"
                  >
                    <td className="py-1.5 pr-3">
                      {formatDate(sale.trade_date)}
                      {sale.settlement_date && (
                        <span className="text-muted block text-xs">data do extrato</span>
                      )}
                    </td>
                    <td className="py-1.5 pr-3">
                      {sale.ticker}{" "}
                      <span className="text-muted text-xs">{KIND_LABEL[sale.kind]}</span>
                      {sale.day_trade && <span className="block text-xs">day trade</span>}
                      {sale.cost_pending && (
                        <span className="text-warn-ink block text-xs">custo a informar</span>
                      )}
                    </td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">
                      {money(sale.gross, hidden)}
                    </td>
                    <td className="py-1.5 text-right">
                      <SignedMoney amount={sale.profit} currency="BRL" hidden={hidden} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {item.estimated && (
            <p className="bg-warn-bg text-warn-ink rounded-xl p-3">
              Alguma venda deste mês (ou do começo do mês seguinte) está com a data de liquidação do
              extrato da B3. Importe o Excel de Negociação para usar a data do pregão.
            </p>
          )}
          {item.day_trade && (
            <p className="bg-warn-bg text-warn-ink rounded-xl p-3">
              Este mês tem day trade (compra e venda do mesmo ativo no mesmo dia). O app casa a
              quantidade do dia pelo preço médio das compras e das vendas e supõe uma corretora só;
              a Receita casa pela ordem dos negócios, na mesma corretora. Confira com a nota de
              corretagem antes de pagar.
            </p>
          )}
          {item.units_exempt && (
            <p className="bg-warn-bg text-warn-ink rounded-xl p-3">
              Este mês tem venda de unit (como TAEE11) contada como ação no limite de isenção. A
              Receita não tem posição oficial sobre units: confira com um contador.
            </p>
          )}
          {doubt && (
            <p className="bg-warn-bg text-warn-ink rounded-xl p-3">
              {doubt} O que falta está no aviso do topo desta aba.
            </p>
          )}
        </div>
      )}
    </li>
  );
}

/** Pagamentos informados de meses que não estão no relatório (sem venda, ou que saíram
 * dele depois de uma mudança nos lançamentos): visíveis para conferir ou desfazer. */
function PaymentsOutsideCard({
  data,
  hidden,
  onChanged,
}: {
  data: MonthlyTax;
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  return (
    <section aria-labelledby="pagamentos-fora" className={CARD}>
      <h2 id="pagamentos-fora" className="font-display text-lg font-semibold">
        Pagamentos sem mês com venda
      </h2>
      <p className="text-muted text-sm">
        DARFs marcados como pagos em meses que hoje não têm venda nos seus lançamentos (o lançamento
        pode ter mudado ou o mês foi informado por engano). Confira e desfaça se não fizer sentido.
      </p>
      <ul className="flex flex-col gap-3">
        {data.payments_outside.map(({ month, payment }) => (
          <li key={month}>
            <DarfPaymentSummary
              item={outsideMonth(month, payment)}
              today={data.today}
              hidden={hidden}
              onChanged={onChanged}
            />
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Um mês "vazio" com o pagamento, só para o resumo e o desfazer reaproveitarem o mês. */
function outsideMonth(month: string, payment: DarfPayment): TaxMonth {
  return {
    month,
    stock_sales: "0.00",
    stock_exemption_limit: "0.00",
    stock_exempt: true,
    pools: [],
    tax_due: "0.00",
    withholding: "0.00",
    withholding_noted: "0.00",
    withholding_day_trade: "0.00",
    withholding_source: "estimated",
    withholding_used: "0.00",
    withholding_left: "0.00",
    carried_in: "0.00",
    darf: "0.00",
    carried_out: "0.00",
    darf_code: "6015",
    due_date: null,
    estimated: false,
    cost_pending: false,
    uncertain: false,
    doubtful_losses: [],
    day_trade: false,
    units_exempt: false,
    sales: [],
    status: "paid",
    payment,
  };
}

function OutsideCard({ data, hidden }: { data: MonthlyTax; hidden: boolean }) {
  return (
    <section aria-labelledby="fora" className={CARD}>
      <h2 id="fora" className="font-display text-lg font-semibold">
        Fora da apuração mensal
      </h2>
      <ul className="flex flex-col gap-2 text-sm">
        {data.outside.map((sale, index) => (
          <li
            key={`${sale.trade_date}-${sale.ticker}-${index}`}
            className="flex flex-wrap justify-between gap-2"
          >
            <span>
              {formatDate(sale.trade_date)} · {sale.ticker}
              {sale.cost_pending && (
                <span className="text-warn-ink block text-xs">custo a informar</span>
              )}
              <span className="text-muted block text-xs">{sale.reason}</span>
            </span>
            <SignedMoney amount={sale.profit} currency={sale.currency} hidden={hidden} />
          </li>
        ))}
      </ul>
    </section>
  );
}
