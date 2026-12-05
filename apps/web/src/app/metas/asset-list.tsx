"use client";

import type { MagicAsset, MagicBasisKey } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import {
  formatDate,
  formatMoney,
  formatPercent,
  formatPerUnit,
  formatQuantity,
  toChartNumber,
} from "@/lib/format";
import { goalStepText, isReached } from "@/lib/magic";

const SECONDARY =
  "border-line hover:bg-mist focus-visible:outline-brand rounded-full border px-3 py-1.5 text-xs font-semibold whitespace-nowrap focus-visible:outline-2";
const TH = "px-3 py-3 font-medium";
const TD = "px-3 py-3.5 align-top tabular-nums";

type Props = {
  assets: MagicAsset[];
  basis: MagicBasisKey;
  hidden: boolean;
  selected: ReadonlySet<string>;
  onToggle: (ticker: string) => void;
  onGoal: (ticker: string) => void;
  onDetail: (ticker: string) => void;
};

/** Um ativo por linha (tabela em telas largas) ou por cartão (celular). */
export function AssetList(props: Props) {
  return (
    <>
      <ul className="grid gap-3 md:grid-cols-2 xl:hidden">
        {props.assets.map((asset) => (
          <li key={asset.ticker} className="bg-surface flex flex-col gap-3 rounded-2xl p-4">
            <div className="flex items-start justify-between gap-3">
              <Name asset={asset} {...props} />
              <Actions asset={asset} {...props} />
            </div>
            <dl className="grid grid-cols-2 gap-3 text-sm tabular-nums">
              <Field label="Você tem">
                <Holding asset={asset} {...props} />
              </Field>
              <Field label="Rende por cota">
                <Income asset={asset} {...props} />
              </Field>
              <Field label="Número mágico">
                <Magic asset={asset} {...props} />
              </Field>
              <Field label="Para chegar lá">
                <Missing asset={asset} {...props} />
              </Field>
              <div className="col-span-2 flex flex-col gap-1">
                <dt className="text-muted text-xs">Meta</dt>
                <dd>
                  <Goal asset={asset} {...props} />
                </dd>
              </div>
            </dl>
          </li>
        ))}
      </ul>
      <div className="bg-surface hidden overflow-x-auto rounded-2xl xl:block">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Número mágico e meta de cada ativo</caption>
          <thead className="text-muted border-line border-b">
            <tr>
              <th scope="col" className={TH}>
                Ativo
              </th>
              <th scope="col" className={TH}>
                Você tem
              </th>
              <th scope="col" className={TH}>
                Rende por cota
              </th>
              <th scope="col" className={TH}>
                Número mágico
              </th>
              <th scope="col" className={TH}>
                Para chegar lá
              </th>
              <th scope="col" className={TH}>
                Meta
              </th>
              <th scope="col" className={TH}>
                <span className="sr-only">Ações</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {props.assets.map((asset) => (
              <tr key={asset.ticker}>
                <th scope="row" className={`${TD} font-normal`}>
                  <Name asset={asset} {...props} />
                </th>
                <td className={TD}>
                  <Holding asset={asset} {...props} />
                </td>
                <td className={TD}>
                  <Income asset={asset} {...props} />
                </td>
                <td className={`${TD} min-w-32`}>
                  <Magic asset={asset} {...props} />
                </td>
                <td className={TD}>
                  <Missing asset={asset} {...props} />
                </td>
                <td className={`${TD} min-w-48`}>
                  <Goal asset={asset} {...props} />
                </td>
                <td className={TD}>
                  <Actions asset={asset} {...props} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

type Cell = Props & { asset: MagicAsset };

function Name({ asset, selected, onToggle }: Cell) {
  return (
    <label className="flex cursor-pointer items-start gap-2.5">
      <input
        type="checkbox"
        checked={selected.has(asset.ticker)}
        onChange={() => onToggle(asset.ticker)}
        className="accent-brand mt-0.5 size-4"
      />
      <span className="flex flex-col">
        <span className="font-semibold">{asset.ticker}</span>
        <span className="text-muted text-xs">{CLASS_LABEL[asset.asset_class]}</span>
      </span>
    </label>
  );
}

function Actions({ asset, onGoal, onDetail }: Cell) {
  return (
    <div className="flex flex-col items-end gap-1.5">
      <button
        type="button"
        onClick={() => onGoal(asset.ticker)}
        aria-label={`${asset.goal ? "Ajustar" : "Definir"} meta de ${asset.ticker}`}
        className={SECONDARY}
      >
        {asset.goal ? "Ajustar meta" : "Definir meta"}
      </button>
      <button
        type="button"
        onClick={() => onDetail(asset.ticker)}
        aria-label={`Mês a mês de ${asset.ticker}`}
        className={SECONDARY}
      >
        Mês a mês
      </button>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-muted text-xs">{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function Holding({ asset, hidden }: Cell) {
  return (
    <div className="flex flex-col">
      <span className="font-medium">{formatQuantity(asset.quantity, hidden)}</span>
      <span className="text-muted text-xs">
        {asset.price === null
          ? "sem preço"
          : `${formatMoney(asset.price, asset.currency, hidden)} ${
              asset.price_source === "quote" ? "hoje" : "(seu médio)"
            }`}
      </span>
    </div>
  );
}

function Income({ asset, basis, hidden }: Cell) {
  const view = asset.bases[basis];
  if (view === null) return <span className="text-muted">sem rendimento</span>;
  const note =
    basis === "last_payment" && asset.last_paid_on
      ? `pago em ${formatDate(asset.last_paid_on)}`
      : basis === "year_average"
        ? `pagou em ${asset.months_paid} ${asset.months_paid === 1 ? "mês" : "meses"} do ano`
        : "por mês";
  return (
    <div className="flex flex-col">
      <span className="font-medium">
        {formatPerUnit(view.income_per_unit, asset.currency, hidden)}
      </span>
      <span className="text-muted text-xs">{note}</span>
    </div>
  );
}

function Magic({ asset, basis, hidden }: Cell) {
  const view = asset.bases[basis];
  if (!view || view.magic_number === null) return <span className="text-muted">—</span>;
  return (
    <div className="flex flex-col gap-1">
      <span className="font-display text-lg font-semibold">
        {formatQuantity(String(view.magic_number), hidden)}
      </span>
      <Bar pct={view.progress_pct} done={isReached(view)} hidden={hidden} />
    </div>
  );
}

function Missing({ asset, basis, hidden }: Cell) {
  const view = asset.bases[basis];
  if (!view || view.magic_number === null) return <span className="text-muted">—</span>;
  if (isReached(view)) return <span className="text-gain font-semibold">✓ já chegou</span>;
  return (
    <div className="flex flex-col">
      <span className="font-medium">
        {formatMoney(view.missing_cost ?? "0", asset.currency, hidden)}
      </span>
      <span className="text-muted text-xs">
        faltam {formatQuantity(view.missing_quantity ?? "0", hidden)} cotas
      </span>
    </div>
  );
}

function Goal({ asset, hidden }: Cell) {
  const goal = asset.goal;
  if (goal === null) return <span className="text-muted">sem meta</span>;
  const amount = (value: string) =>
    goal.kind === "value"
      ? formatMoney(value, asset.currency, hidden)
      : `${formatQuantity(value, hidden)} cotas`;
  const target = goal.active ?? goal.steps[goal.steps.length - 1]?.target ?? "0";
  return (
    <div className="flex flex-col gap-1">
      <span className="font-medium">
        {goal.current === null ? "sem preço para medir" : amount(goal.current)}
        <span className="text-muted font-normal"> de {amount(target)}</span>
      </span>
      <Bar pct={goal.progress_pct} done={goal.done} hidden={hidden} />
      <span className="text-muted text-xs">
        {goalStepText(goal)}
        {!goal.done && goal.missing !== null && (
          <>
            {" · faltam "}
            {amount(goal.missing)}
            {goal.kind === "value" && goal.missing_quantity !== null
              ? ` (cerca de ${formatQuantity(goal.missing_quantity, hidden)} cotas)`
              : goal.kind === "quantity" && goal.missing_cost !== null
                ? ` (${formatMoney(goal.missing_cost, asset.currency, hidden)})`
                : ""}
          </>
        )}
      </span>
    </div>
  );
}

/** Quanto do caminho já foi: barra e percentual; ao chegar, cor, sinal e texto. */
function Bar({ pct, done, hidden }: { pct: string | null; done: boolean; hidden: boolean }) {
  if (pct === null) return null;
  const width = hidden ? 0 : Math.min(toChartNumber(pct), 100);
  return (
    <span className="flex items-center gap-2">
      <span aria-hidden="true" className="bg-mist h-1.5 w-full min-w-16 rounded-full">
        <span
          className={`block h-full rounded-full ${done ? "bg-gain" : "bg-brand"}`}
          style={{ width: `${width}%` }}
        />
      </span>
      <span className={`shrink-0 text-xs ${done ? "text-gain font-semibold" : "text-muted"}`}>
        {done && "✓ "}
        {formatPercent(pct, hidden)}
      </span>
    </span>
  );
}
