"use client";

import { useRef, useState } from "react";

import * as api from "@/lib/api";
import type { FixedIncomeComparison } from "@/lib/api";
import { INDEX_LABEL, type IndexKind, RATE_EXAMPLE } from "@/lib/fixed-income";
import {
  addMonths,
  type CompareInput,
  compareInput,
  type CompareProduct,
  type CompareRow,
  MAX_OPTIONS,
  PRODUCT_LABEL,
  type RankedOption,
  rankOptions,
  START_ROWS,
  TERMS,
} from "@/lib/fixed-income-compare";
import { formatDate, formatMoney, formatShare } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { MoneyInput, PercentInput } from "@/components/number-input";
import { usePortfolio } from "@/components/portfolio-provider";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  KPI_2,
  KPI_LABEL,
  LABEL,
  NOTICE,
  ROW_QUIET,
  SUBTITLE,
} from "@/components/ui";

type Answer = { rows: CompareRow[]; input: CompareInput; comparison: FixedIncomeComparison };

/** "Qual rende mais depois do imposto?": CDB, letras e Tesouro no mesmo prazo. Nada é salvo. */
export function ComparatorView() {
  const { hidden, retry } = usePortfolio();
  const today = todayIso();
  const [amount, setAmount] = useState("10000");
  const [until, setUntil] = useState(() => addMonths(today, 24));
  const [rows, setRows] = useState<CompareRow[]>(START_ROWS);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Mudou um campo com um pedido no ar: a resposta antiga não vale mais.
  const latest = useRef(0);

  function changed() {
    latest.current += 1;
    setBusy(false);
    setAnswer(null);
    setError(null);
  }
  const changeRow = (id: number, next: Partial<CompareRow>) => {
    changed();
    setRows((current) => current.map((row) => (row.id === id ? { ...row, ...next } : row)));
  };

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    changed();
    const input = compareInput({ amount, until, rows }, today);
    if (typeof input === "string") {
      setError(input);
      return;
    }
    const mine = (latest.current += 1);
    setBusy(true);
    try {
      const comparison = await api.compareFixedIncome(input);
      if (mine === latest.current) setAnswer({ rows, input, comparison });
    } catch (err) {
      if (mine !== latest.current) return;
      if (err instanceof api.UnauthorizedError) {
        await retry(); // sessão expirada: a moldura leva ao login
        return;
      }
      setError(err instanceof Error ? err.message : "Não foi possível comparar.");
    } finally {
      if (mine === latest.current) setBusy(false);
    }
  }

  if (hidden) {
    return (
      <div className={CARD}>
        <h1 className={CARD_TITLE}>Comparador de renda fixa</h1>
        <p className="text-muted text-sm">
          Escondido junto com os valores. Toque no olho no topo (&quot;Mostrar valores&quot;) para
          comparar.
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <section aria-labelledby="comparador-titulo" className={CARD}>
        <div>
          <h1 id="comparador-titulo" className={CARD_TITLE}>
            Qual rende mais depois do imposto?
          </h1>
          <p className={SUBTITLE}>
            Uma aplicação feita hoje e resgatada inteira na data escolhida. As taxas abaixo são só
            exemplos: troque pelas que ofereceram a você. Nada é salvo.
          </p>
        </div>
        <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className={LABEL}>
              Valor a aplicar (R$)
              <MoneyInput
                value={amount}
                onChange={(event) => {
                  changed();
                  setAmount(event.target.value);
                }}
                aria-describedby={error ? "comparador-erro" : undefined}
                className={FIELD}
              />
            </label>
            <label className={LABEL}>
              Data do resgate
              <input
                type="date"
                value={until}
                min={today}
                onChange={(event) => {
                  changed();
                  setUntil(event.target.value);
                }}
                aria-describedby={error ? "comparador-erro" : undefined}
                className={FIELD}
              />
            </label>
          </div>
          <div role="group" aria-label="Prazo" className="flex flex-wrap gap-2">
            {TERMS.map((term) => {
              const date = addMonths(today, term.months);
              return (
                <button
                  key={term.months}
                  type="button"
                  aria-pressed={until === date}
                  onClick={() => {
                    changed();
                    setUntil(date);
                  }}
                  className="border-line aria-pressed:bg-brand aria-pressed:text-on-brand aria-pressed:border-brand focus-visible:outline-brand min-h-11 rounded-full border px-4 text-sm focus-visible:outline-2 sm:min-h-9"
                >
                  {term.label}
                </button>
              );
            })}
          </div>
          <div className="flex flex-col gap-4">
            {rows.map((row, index) => (
              <OptionFields
                key={row.id}
                row={row}
                position={index + 1}
                onChange={(next) => changeRow(row.id, next)}
                onRemove={
                  rows.length > 1
                    ? () => {
                        changed();
                        setRows((current) => current.filter((item) => item.id !== row.id));
                      }
                    : null
                }
              />
            ))}
          </div>
          <div className="flex flex-wrap gap-3">
            <button type="submit" disabled={busy} className={BTN_PRIMARY}>
              {busy ? "Calculando…" : "Comparar"}
            </button>
            {rows.length < MAX_OPTIONS && (
              <button
                type="button"
                onClick={() => {
                  changed();
                  const id = Math.max(...rows.map((row) => row.id)) + 1;
                  setRows([...rows, { id, product: "cdb", kind: "prefixed", rate: "" }]);
                }}
                className={BTN_SECONDARY}
              >
                Adicionar opção
              </button>
            )}
          </div>
        </form>
        {error && (
          <p id="comparador-erro" role="alert" className="text-loss text-sm">
            {error}
          </p>
        )}
      </section>
      <div role="status">
        {answer && (
          <CompareResult
            options={rankOptions(answer.rows, answer.input, answer.comparison)}
            input={answer.input}
            comparison={answer.comparison}
          />
        )}
      </div>
    </div>
  );
}

function OptionFields({
  row,
  position,
  onChange,
  onRemove,
}: {
  row: CompareRow;
  position: number;
  onChange: (next: Partial<CompareRow>) => void;
  onRemove: (() => void) | null;
}) {
  return (
    <fieldset className="border-line grid gap-3 border-t pt-4 sm:grid-cols-[2fr_2fr_1fr_auto] sm:items-end">
      <legend className="sr-only">Opção {position}</legend>
      <label className={LABEL}>
        Investimento
        <select
          value={row.product}
          onChange={(event) => onChange({ product: event.target.value as CompareProduct })}
          className={FIELD}
        >
          {Object.entries(PRODUCT_LABEL).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label className={LABEL}>
        Rende
        <select
          value={row.kind}
          onChange={(event) => onChange({ kind: event.target.value as IndexKind, rate: "" })}
          className={FIELD}
        >
          {Object.entries(INDEX_LABEL).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label className={LABEL}>
        Taxa (%)
        <PercentInput
          value={row.rate}
          placeholder={RATE_EXAMPLE[row.kind]}
          onChange={(event) => onChange({ rate: event.target.value })}
          className={FIELD}
        />
      </label>
      {onRemove && (
        <button
          type="button"
          onClick={onRemove}
          aria-label={`Remover a opção ${position}`}
          className={`${ROW_QUIET} justify-self-start sm:mb-1`}
        >
          Remover
        </button>
      )}
    </fieldset>
  );
}

/** Do maior líquido para o menor, com o imposto e a taxa que um CDB precisaria ter. */
export function CompareResult({
  options,
  input,
  comparison,
}: {
  options: RankedOption[];
  input: CompareInput;
  comparison: FixedIncomeComparison;
}) {
  const { premises } = comparison;
  const used = new Set(input.options.map((option) => option.indexer.kind));
  // O CDI entra sempre: é ele que mede o "CDB equivalente".
  const assumed = [
    premises?.cdi_annual_pct && `CDI de ${formatShare(premises.cdi_annual_pct)} ao ano`,
    used.has("selic") &&
      premises?.selic_annual_pct &&
      `Selic de ${formatShare(premises.selic_annual_pct)} ao ano`,
    used.has("ipca") &&
      premises?.ipca_12m_pct &&
      `IPCA de ${formatShare(premises.ipca_12m_pct)} ao ano`,
  ].filter(Boolean);
  return (
    <section aria-labelledby="comparador-resultado" className={CARD}>
      <div>
        <h2 id="comparador-resultado" className={CARD_TITLE}>
          {formatMoney(input.amount, "BRL")} até {formatDate(input.until)}
        </h2>
        <p className={SUBTITLE}>Do que deixa mais dinheiro no bolso para o que deixa menos.</p>
      </div>
      <ol className="divide-line flex flex-col divide-y">
        {options.map((option) => (
          <li key={option.id} className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0">
            <h3 className="flex flex-wrap items-center gap-2 font-semibold">
              {option.title}
              {option.best && (
                <span className="bg-mist text-brand rounded-full px-2.5 py-0.5 text-xs font-semibold">
                  Maior líquido
                </span>
              )}
            </h3>
            {option.outcome ? (
              <Outcome outcome={option.outcome} />
            ) : (
              <p className="text-muted text-sm">
                Sem cálculo agora: o Banco Central não respondeu com o índice desta opção. Tente de
                novo mais tarde.
              </p>
            )}
          </li>
        ))}
      </ol>
      <div className={`${NOTICE} flex flex-col gap-2`}>
        {assumed.length > 0 && (
          <p>
            Supõe {new Intl.ListFormat("pt-BR").format(assumed as string[])} até o resgate, como nos
            últimos dados do Banco Central. Se mudarem, o resultado muda.
          </p>
        )}
        <p>
          &quot;CDB equivalente&quot; é quanto do CDI um CDB teria de pagar para deixar o mesmo
          dinheiro, já com o imposto dele.
        </p>
        <p>
          Confira se dá para resgatar na data: letras e CDBs podem ter carência. No Tesouro, a taxa
          de custódia da B3 e os juros semestrais não entram e, antes do vencimento, vale o preço do
          dia.
        </p>
      </div>
      <p className="text-muted text-xs">
        IOF e IR estimados: tabela regressiva da Lei 11.033/2004 e IOF do Decreto 6.306/2007; LCI,
        LCA, CRI, CRA e LIG emitidos e aplicados até 31/12/2026 são isentos e, desde 2027, pagam 5%
        (Lei 15.588/2026). Título antigo comprado de outro investidor depois de 2026 segue isento,
        mas aqui aparece com 5%. Antes de 30 dias, o IOF de LCI e LIG não entra na conta. Confira
        com um contador; regras podem mudar. Não é recomendação de compra.
      </p>
    </section>
  );
}

function Outcome({ outcome }: { outcome: api.FixedIncomeOutcome }) {
  const taxes = [`IR ${formatMoney(outcome.income_tax, "BRL")}`];
  if (outcome.iof !== "0.00") taxes.push(`IOF ${formatMoney(outcome.iof, "BRL")}`);
  return (
    <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <div>
        <dt className={KPI_LABEL}>Você recebe</dt>
        <dd className={KPI_2}>{formatMoney(outcome.net, "BRL")}</dd>
      </div>
      <div>
        <dt className={KPI_LABEL}>Imposto</dt>
        <dd className="tabular-nums">
          {taxes.join(" + ")}
          <span className="text-muted block text-xs">
            de {formatMoney(outcome.gross, "BRL")} brutos
          </span>
        </dd>
      </div>
      <div>
        <dt className={KPI_LABEL}>Líquido ao ano</dt>
        <dd className="text-lg font-semibold tabular-nums">
          {outcome.net_annual_pct ? formatShare(outcome.net_annual_pct) : "—"}
        </dd>
      </div>
      <div>
        <dt className={KPI_LABEL}>CDB equivalente</dt>
        <dd className="text-lg font-semibold tabular-nums">
          {outcome.cdb_cdi_pct ? `${formatShare(outcome.cdb_cdi_pct)} do CDI` : "—"}
        </dd>
      </div>
    </dl>
  );
}
