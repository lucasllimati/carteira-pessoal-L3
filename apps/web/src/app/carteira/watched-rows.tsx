import { AssetLink } from "@/components/asset-link";
import { Sparkline } from "@/components/sparkline";
import { BTN_LINK } from "@/components/ui";
import type { WatchItem } from "@/lib/api";
import { COLUMN_LABEL, type ColumnKey, type WatchedAsset, watchedTrend } from "@/lib/class-boxes";
import { formatClose, formatPercent, formatShare, isNegative } from "@/lib/format";
import { formatPriceToBook, priceToBook } from "@/lib/fund-report";
import { periodLabel } from "@/lib/price-trend";

import { Dash } from "./shared";

/** As colunas que um ativo sem compra consegue preencher. */
export const WATCHED_COLUMNS: ReadonlySet<ColumnKey> = new Set([
  "ticker",
  "price",
  "trend",
  "yield",
  "buy",
]);

type Props = {
  asset: WatchedAsset;
  days: number;
  /** O desempenho ainda está chegando. */
  loading: boolean;
  bookValues: ReadonlyMap<string, string>;
  onEdit: (item: WatchItem) => void;
};

const Waiting = ({ loading }: { loading: boolean }) => (loading ? <>…</> : <Dash />);

function Price({ asset: { item, side }, bookValues }: Pick<Props, "asset" | "bookValues">) {
  const price = item.market_price ?? side?.last_close ?? null;
  if (price === null) return <>sem cotação</>;
  const book = bookValues.get(item.ticker);
  const multiple = book === undefined ? null : priceToBook(price, book);
  return (
    <>
      {formatClose(price, item.currency)}
      {item.day_change_pct !== null && (
        <span className="block text-xs">{formatPercent(item.day_change_pct)} hoje</span>
      )}
      {multiple !== null && (
        <span className="block text-xs">P/VP {formatPriceToBook(multiple)}</span>
      )}
    </>
  );
}

function Trend({
  asset: { item, side },
  days,
  loading,
}: Pick<Props, "asset" | "days" | "loading">) {
  const trend = watchedTrend(side, days);
  if (trend === null) return <Waiting loading={loading} />;
  return (
    <span className="inline-flex items-center justify-end gap-2">
      {/* Sem o tom de ganho ou perda: a linha inteira é cinza. */}
      <Sparkline
        points={trend.points}
        change={null}
        label={`${item.ticker} em ${periodLabel(days)}`}
      />
      <span className="min-w-16 text-xs">
        {trend.change === null ? <Dash /> : formatPercent(trend.change)}
      </span>
    </span>
  );
}

function Yield({ asset: { item, side }, loading }: Pick<Props, "asset" | "loading">) {
  if (!side?.yield_pct) return <Waiting loading={loading} />;
  return (
    <>
      {formatShare(side.yield_pct)}
      {side.paid_12m !== null && (
        <span className="block text-xs">{formatClose(side.paid_12m, item.currency)} por cota</span>
      )}
    </>
  );
}

/** Pelo preço teto que a pessoa pôs; sem ele, nada a dizer. */
const ceilingText = ({ ceiling_gap_pct: gap }: WatchItem) =>
  gap === null ? null : isNegative(gap) ? "acima do seu teto" : "abaixo do seu teto";

const Edit = ({ item, onEdit }: { item: WatchItem; onEdit: Props["onEdit"] }) => (
  <button
    type="button"
    onClick={() => onEdit(item)}
    aria-label={`Editar ${item.ticker}, acompanhado`}
    className={`${BTN_LINK} text-xs`}
  >
    Editar
  </button>
);

/** A linha do acompanhado na tabela da classe: as mesmas colunas, em cinza. */
export function WatchedRow({ columns, ...props }: Props & { columns: readonly ColumnKey[] }) {
  const { item } = props.asset;
  return (
    <tr className="text-muted group hover:bg-mist/60">
      {columns.map((key) =>
        key === "ticker" ? (
          <th
            key={key}
            scope="row"
            className="bg-surface group-hover:bg-mist sticky left-0 z-10 py-3 pr-3 pl-4 text-left font-medium"
          >
            <span className="flex items-center justify-between gap-3">
              <AssetLink ticker={item.ticker} />
              <Edit item={item} onEdit={props.onEdit} />
            </span>
            <span
              title={item.note ?? undefined}
              className="block max-w-44 truncate text-xs font-normal"
            >
              acompanhando{item.note && ` · ${item.note}`}
            </span>
          </th>
        ) : (
          <td
            key={key}
            className={`px-3 py-3 whitespace-nowrap tabular-nums last:pr-4 ${key === "broker" ? "" : "text-right"}`}
          >
            {cell(key)}
          </td>
        ),
      )}
    </tr>
  );

  function cell(key: ColumnKey) {
    switch (key) {
      case "price":
        return <Price {...props} />;
      case "trend":
        return <Trend {...props} />;
      case "yield":
        return <Yield {...props} />;
      case "buy":
        return <span className="text-xs">{ceilingText(item) ?? <Dash />}</span>;
      default:
        return <Dash />;
    }
  }
}

/** O acompanhado no celular: uma linha que abre no toque, como a dos outros ativos. */
export function WatchedCard({ showMarket, ...props }: Props & { showMarket: boolean }) {
  const { asset, days, onEdit } = props;
  const { item, side } = asset;
  const price = item.market_price ?? side?.last_close ?? null;
  const change = watchedTrend(side, days)?.change ?? null;
  const ceiling = ceilingText(item);
  return (
    <li className="text-muted">
      <details>
        <summary className="flex min-h-11 cursor-pointer items-center gap-2 text-sm tabular-nums">
          <span className="py-1 font-medium">
            {item.ticker}
            <span className="block text-xs font-normal">acompanhando</span>
          </span>
          {showMarket && (
            <>
              <span className="ml-auto">
                {price === null ? <Dash /> : formatClose(price, item.currency)}
              </span>
              <span className="w-20 text-right">
                {change === null ? <Waiting loading={props.loading} /> : formatPercent(change)}
              </span>
            </>
          )}
        </summary>
        <div className="flex flex-col gap-3 pb-3 text-sm tabular-nums">
          {item.note && <p className="break-words">{item.note}</p>}
          {showMarket && (
            <div className="flex flex-wrap items-start justify-between gap-2">
              <span>
                <Price {...props} />
              </span>
              <Trend {...props} />
            </div>
          )}
          <dl className="grid grid-cols-2 gap-3">
            {showMarket && (
              <div>
                <dt className="text-xs">{COLUMN_LABEL.yield}</dt>
                <dd>
                  <Yield {...props} />
                </dd>
              </div>
            )}
            {ceiling && (
              <div>
                <dt className="text-xs">{COLUMN_LABEL.buy}</dt>
                <dd>{ceiling}</dd>
              </div>
            )}
          </dl>
          <div className="flex flex-wrap justify-between gap-3">
            <AssetLink ticker={item.ticker} />
            <Edit item={item} onEdit={onEdit} />
          </div>
        </div>
      </details>
    </li>
  );
}
