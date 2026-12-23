"use client";

import { useCallback, useMemo, useState } from "react";

import { Pulse } from "@/components/card";
import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow, type Stat } from "@/components/charts/stat-row";
import { LoadError } from "@/components/load-error";
import { ShowMore } from "@/components/show-more";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import {
  formatCompactQuantity,
  formatMonth,
  formatMonthLong,
  formatQuantity,
  toChartNumber,
} from "@/lib/format";
import { todayIso } from "@/lib/forms";
import {
  defaultPeriod,
  inPeriod,
  QUANTITY_PERIODS,
  quantityHistory,
  type QuantityHistory,
  type QuantityMonth,
  type QuantityPeriod,
} from "@/lib/position-history";

const TABLE_ROWS = 12;
const CELL = "px-3 py-2";
const NUM = `${CELL} text-right tabular-nums whitespace-nowrap`;
const SERIES = [{ name: "Quantidade ao fim do mês", colorClass: "bg-[var(--cat-1)]" }];

/** "0" vira traço; evento com sinal ("+120", "-198"); compra e venda vêm sempre positivas. */
function change(value: string, hidden: boolean, signed = false): string {
  if (value === "0") return "—";
  if (hidden) return formatQuantity(value, true);
  const text = formatQuantity(value);
  return signed && !value.startsWith("-") ? `+${text}` : text;
}

/**
 * Quantidade ao longo do tempo: quantas cotas ou ações o ativo teve ao fim de cada mês e o
 * que mudou nele (compras, vendas e eventos). Sai do histórico completo do ativo, o mesmo da
 * tabela no fim da página, então também mostra ativos que já foram vendidos por inteiro.
 * `version` sobe depois de uma edição para reler.
 */
export function PositionHistoryCard({
  ticker,
  hidden,
  version,
}: {
  ticker: string;
  hidden: boolean;
  version: number;
}) {
  // eslint-disable-next-line react-hooks/exhaustive-deps -- `version` só força a releitura depois de editar uma linha
  const load = useCallback(() => api.getAssetHistory(ticker), [ticker, version]);
  const history = useResource(load);

  return (
    <section aria-labelledby="quantidade-ativo" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="quantidade-ativo" className={CARD_TITLE}>
          Quantidade ao longo do tempo
        </h2>
        <p className={SUBTITLE}>
          Quanto você tinha ao fim de cada mês e o que mudou nele: compras, vendas e eventos
          (desdobramento, bonificação, subscrição). Proventos não mudam a quantidade.
        </p>
      </div>
      {history.state.kind === "loading" && (
        <Pulse label="Carregando a quantidade…" className="bg-mist h-56 rounded-xl" />
      )}
      {history.state.kind === "error" && (
        <LoadError message={history.state.message} onRetry={history.reload} />
      )}
      {history.state.kind === "ready" && (
        <Body ticker={ticker} rows={history.state.data} hidden={hidden} />
      )}
    </section>
  );
}

function Body({
  ticker,
  rows,
  hidden,
}: {
  ticker: string;
  rows: api.AssetHistoryRow[];
  hidden: boolean;
}) {
  const result = useMemo(() => {
    try {
      return quantityHistory(rows, todayIso().slice(0, 7));
    } catch {
      // Quantidade fora do formato da API: não derruba a página do ativo.
      return "invalid" as const;
    }
  }, [rows]);
  if (result === "invalid") {
    return (
      <p className="text-muted text-sm">
        Não consegui montar a quantidade deste ativo. Confira as linhas do histórico completo, mais
        abaixo.
      </p>
    );
  }
  if (!result) {
    return (
      <p className="text-muted text-sm">
        Nenhuma compra, venda ou evento deste ativo ainda. O histórico começa no primeiro
        lançamento.
      </p>
    );
  }
  return <Series ticker={ticker} result={result} hidden={hidden} />;
}

function Series({
  ticker,
  result,
  hidden,
}: {
  ticker: string;
  result: QuantityHistory;
  hidden: boolean;
}) {
  // Enquanto a pessoa não escolhe, o período acompanha o histórico (depois de editar uma linha
  // antiga, o padrão passa a mostrar a mudança).
  const [chosen, setChosen] = useState<QuantityPeriod | null>(null);
  const period = chosen ?? defaultPeriod(result.months.length);
  const [rowsShown, setRowsShown] = useState(TABLE_ROWS);
  const shown = inPeriod(result.months, period);
  const changed = [...shown].reverse().filter((month) => month.moved);

  const stats: Stat[] = [
    { label: "Quantidade hoje", value: formatQuantity(result.current, hidden) },
    {
      label: "Maior quantidade",
      value: formatQuantity(result.peak.quantity, hidden),
      note: `em ${formatMonthLong(result.peak.month)}`,
    },
    { label: "Comprou no total", value: formatQuantity(result.bought, hidden) },
    { label: "Vendeu no total", value: formatQuantity(result.sold, hidden) },
  ];
  const peakMonth = result.peak.month;

  return (
    <div className="flex flex-col gap-5">
      <StatRow stats={stats} />

      <div
        role="group"
        aria-label="Período da quantidade"
        className="bg-mist inline-flex self-start rounded-full p-1 text-sm"
      >
        {QUANTITY_PERIODS.map((option) => (
          <button
            key={option.value}
            type="button"
            aria-pressed={option.value === period}
            onClick={() => {
              setChosen(option.value);
              setRowsShown(TABLE_ROWS);
            }}
            className={`focus-visible:outline-brand rounded-full px-3 py-1 focus-visible:outline-2 ${
              option.value === period
                ? "bg-accent text-on-accent font-semibold"
                : "text-muted hover:text-ink"
            }`}
          >
            {option.label}
          </button>
        ))}
      </div>

      <ColumnChart
        hidden={hidden}
        ariaLabel={`Quantidade de ${ticker} ao fim de cada mês`}
        series={SERIES}
        extraNames={["Comprou", "Vendeu", "Eventos"]}
        formatTick={(value) => formatCompactQuantity(value, hidden)}
        // Escreve só o valor de hoje e o da maior quantidade (rótulo seletivo). O do pico só
        // aparece quando a coluna chega a ele ao fim do mês e não está colada na de hoje.
        valueLabels={shown.map((month, index) => {
          const fromEnd = shown.length - 1 - index;
          const isPeak = month.month === peakMonth && month.end === result.peak.quantity;
          return month.end !== "0" && (fromEnd === 0 || (isPeak && fromEnd >= 3))
            ? formatQuantity(month.end, hidden)
            : null;
        })}
        columns={shown.map((month) => ({
          key: month.month,
          label: formatMonth(month.month),
          title: formatMonthLong(month.month),
          values: [toChartNumber(month.end)],
          texts: [formatQuantity(month.end, hidden)],
          extras: [
            change(month.bought, hidden),
            change(month.sold, hidden),
            change(month.events, hidden, true),
          ],
        }))}
      />

      {changed.length > 0 && (
        <div className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">O que mudou, mês a mês</h3>
          <ChangesTable ticker={ticker} months={changed.slice(0, rowsShown)} hidden={hidden} />
          {changed.length > rowsShown && (
            <ShowMore
              remaining={changed.length - rowsShown}
              onClick={() => setRowsShown((count) => count + TABLE_ROWS)}
            />
          )}
        </div>
      )}
    </div>
  );
}

function ChangesTable({
  ticker,
  months,
  hidden,
}: {
  ticker: string;
  months: QuantityMonth[];
  hidden: boolean;
}) {
  const caption = `O que mudou na quantidade de ${ticker}, mês a mês, do mais novo ao mais antigo`;
  // Nome curto para a região: o `caption` da tabela já diz o resto, e o leitor de tela não repete.
  return (
    <div
      role="region"
      tabIndex={0}
      aria-label={`Mudanças de quantidade de ${ticker}`}
      className="border-line focus-visible:outline-brand relative overflow-x-auto rounded-xl border focus-visible:outline-2"
    >
      <table className="w-full text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-mist text-muted text-left text-xs">
          <tr>
            <th scope="col" className={CELL}>
              Mês
            </th>
            {["Tinha", "Comprou", "Vendeu", "Eventos", "Ficou com"].map((label) => (
              <th key={label} scope="col" className={`${CELL} text-right`}>
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {months.map((month) => (
            <tr key={month.month} className="border-line border-t">
              <th scope="row" className={`${CELL} text-left font-normal whitespace-nowrap`}>
                {formatMonthLong(month.month)}
              </th>
              <td className={NUM}>{formatQuantity(month.start, hidden)}</td>
              <td className={NUM}>{change(month.bought, hidden)}</td>
              <td className={NUM}>{change(month.sold, hidden)}</td>
              <td className={NUM}>{change(month.events, hidden, true)}</td>
              <td className={`${NUM} font-semibold`}>{formatQuantity(month.end, hidden)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
