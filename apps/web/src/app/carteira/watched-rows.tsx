import { AssetLink } from "@/components/asset-link";
import { Sparkline } from "@/components/sparkline";
import { BTN_LINK } from "@/components/ui";
import type { WatchItem } from "@/lib/api";
import {
  COLUMN_LABEL,
  type ColumnKey,
  type WatchedAsset,
  watchedRange,
  watchedTrend,
  yieldAtCeiling,
} from "@/lib/class-boxes";
import { formatClose, formatPercent, formatShare, isNegative } from "@/lib/format";
import { formatPriceToBook, priceToBook } from "@/lib/fund-report";
import { periodLabel } from "@/lib/price-trend";

import { Dash } from "./shared";

/** As colunas que um ativo sem compra consegue preencher. */
export const WATCHED_COLUMNS: ReadonlySet<ColumnKey> = new Set([
  "ticker",
  "average",
  "price",
  "trend",
  "result",
  "total_return",
  "income",
  "yield",
  "yield_on_cost",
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

function Yield({ asset: { side }, loading }: Pick<Props, "asset" | "loading">) {
  return side?.yield_pct ? <>{formatShare(side.yield_pct)}</> : <Waiting loading={loading} />;
}

const Small = ({ children }: { children: React.ReactNode }) => (
  <span className="block text-xs">{children}</span>
);

/** Menor e maior preço do último ano e onde o de hoje está entre eles. */
function Range({ asset: { item, side } }: Pick<Props, "asset">) {
  const range = watchedRange(side);
  if (range === null) return null;
  return (
    <span className="mt-1 block text-xs">
      <span
        aria-hidden="true"
        className="bg-line relative mb-1 block h-1 w-full min-w-24 rounded-full"
      >
        <span
          className="bg-muted absolute top-1/2 size-2 -translate-x-1/2 -translate-y-1/2 rounded-full"
          style={{ left: `${range.position}%` }}
        />
      </span>
      12 meses: {formatClose(range.low, item.currency)} a {formatClose(range.high, item.currency)}
    </span>
  );
}

function Ceiling({ asset: { item } }: Pick<Props, "asset">) {
  if (item.ceiling_price === null) return <Dash />;
  return (
    <>
      {formatClose(item.ceiling_price, item.currency)}
      <Small>seu teto</Small>
    </>
  );
}

/** Quanto falta para o teto: aqui ele faz o papel que o preço médio tem nos seus ativos. */
function Gap({ asset: { item } }: Pick<Props, "asset">) {
  const gap = item.ceiling_gap_pct;
  if (gap === null) return <Dash />;
  return (
    <>
      {formatShare(gap.replace("-", ""))}
      <Small>{isNegative(gap) ? "acima do teto" : "abaixo do teto"}</Small>
    </>
  );
}

function YearReturn({ asset: { side }, loading }: Pick<Props, "asset" | "loading">) {
  if (!side?.total) return <Waiting loading={loading} />;
  return (
    <>
      {formatPercent(side.total)}
      <Small>12 meses, com proventos</Small>
    </>
  );
}

function Paid({ asset: { item, side }, loading }: Pick<Props, "asset" | "loading">) {
  if (!side?.paid_12m) return <Waiting loading={loading} />;
  return (
    <>
      {formatClose(side.paid_12m, item.currency)}
      <Small>por cota, 12 meses</Small>
    </>
  );
}

function CeilingYield({ asset }: Pick<Props, "asset">) {
  const found = yieldAtCeiling(asset);
  if (found === null) return <Dash />;
  return (
    <>
      {formatShare(found)}
      <Small>no seu teto</Small>
    </>
  );
}

/** Setor e segmento do cadastro; `null` sem eles. */
const placeText = ({ profile }: WatchedAsset) =>
  [profile?.sector, profile?.segment].filter(Boolean).join(" · ") || null;

/** Pelo preço teto que a pessoa pôs; sem ele, nada a dizer. */
const ceilingText = ({ ceiling_gap_pct: gap }: WatchItem) =>
  gap === null ? null : isNegative(gap) ? "acima do seu teto" : "abaixo do seu teto";

/** "acompanhando · nota 5": o que diz embaixo do código. */
const watchedText = ({ priority }: WatchItem) =>
  priority === null ? "acompanhando" : `acompanhando · nota ${priority}`;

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
  const place = placeText(props.asset);
  return (
    <tr className="text-muted bg-mist/40 group hover:bg-mist/60">
      {columns.map((key) =>
        key === "ticker" ? (
          <th
            key={key}
            scope="row"
            // Parada na rolagem: o mesmo cinza da linha, mas opaco.
            className="sticky left-0 z-10 bg-[color-mix(in_srgb,var(--mist)_40%,var(--surface))]! py-3 pr-3 pl-4 text-left font-medium group-hover:bg-[color-mix(in_srgb,var(--mist)_60%,var(--surface))]!"
          >
            <span className="flex items-center justify-between gap-3">
              <AssetLink ticker={item.ticker} />
              <Edit item={item} onEdit={props.onEdit} />
            </span>
            <span
              title={item.note ?? undefined}
              className="block max-w-44 truncate text-xs font-normal"
            >
              {watchedText(item)}
              {item.note && ` · ${item.note}`}
            </span>
            {place && (
              <span title={place} className="block max-w-44 truncate text-xs font-normal">
                {place}
              </span>
            )}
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
        return (
          <>
            <Trend {...props} />
            <Range {...props} />
          </>
        );
      case "average":
        return <Ceiling {...props} />;
      case "result":
        return <Gap {...props} />;
      case "total_return":
        return <YearReturn {...props} />;
      case "income":
        return <Paid {...props} />;
      case "yield_on_cost":
        return <CeilingYield {...props} />;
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
  const place = placeText(asset);
  const facts: [string, React.ReactNode][] = [
    ...(showMarket
      ? ([
          ["Rentabilidade", <YearReturn key="year" {...props} />],
          ["Proventos", <Paid key="paid" {...props} />],
          [COLUMN_LABEL.yield, <Yield key="yield" {...props} />],
        ] as [string, React.ReactNode][])
      : []),
    ...(item.ceiling_price !== null
      ? ([["Preço teto", <Ceiling key="ceiling" {...props} />]] as [string, React.ReactNode][])
      : []),
    ...(showMarket && yieldAtCeiling(asset) !== null
      ? ([["Yield no teto", <CeilingYield key="at" {...props} />]] as [string, React.ReactNode][])
      : []),
    ...(ceiling ? ([[COLUMN_LABEL.buy, ceiling]] as [string, React.ReactNode][]) : []),
  ];
  return (
    <li className="text-muted bg-mist/40 -mx-2 rounded-lg px-2">
      <details>
        <summary className="flex min-h-11 cursor-pointer items-center gap-2 text-sm tabular-nums">
          <span className="py-1 font-medium">
            {item.ticker}
            <span className="block text-xs font-normal">{watchedText(item)}</span>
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
          {place && <p className="text-xs">{place}</p>}
          {item.note && <p className="break-words">{item.note}</p>}
          {showMarket && (
            <div className="flex flex-wrap items-start justify-between gap-2">
              <span>
                <Price {...props} />
              </span>
              <Trend {...props} />
            </div>
          )}
          {showMarket && <Range {...props} />}
          <dl className="grid grid-cols-2 gap-3">
            {facts.map(([name, value]) => (
              <div key={name}>
                <dt className="text-xs">{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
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
