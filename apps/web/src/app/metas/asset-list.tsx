"use client";

import { useState } from "react";

import type { MagicAsset, MagicBasisKey, MagicLevel } from "@/lib/api";
import { classNameOf } from "@/lib/class-key";
import {
  formatDate,
  formatMoney,
  formatShare,
  formatPerUnit,
  formatQuantity,
  toChartNumber,
} from "@/lib/format";
import { goalStepText, isReached, levelMeaning } from "@/lib/magic";
import { ShowMore } from "@/components/show-more";
import { ROW_ACTION } from "@/components/ui";

const TH = "px-3 py-3 font-medium";
const TD = "px-3 py-3.5 align-top tabular-nums";

/** Cartões à vista no celular antes do "Mostrar mais". */
const CARDS = 10;
/** Linhas da tabela em telas largas. */
const ROWS = 20;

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
  const [all, setAll] = useState(false);
  const cards = all ? props.assets.length : CARDS;
  const lines = all ? props.assets.length : ROWS;
  return (
    <>
      <ul className="grid gap-3 md:grid-cols-2 xl:hidden">
        {props.assets.slice(0, cards).map((asset) => (
          <li key={asset.ticker} className="bg-surface flex flex-col gap-3 rounded-2xl p-4">
            <Name asset={asset} {...props} />
            {/* No celular, a meta fica à vista; as contas por trás dela abrem com um toque. */}
            <Goal asset={asset} {...props} />
            <Actions asset={asset} {...props} row />
            <details>
              <summary className="text-brand flex min-h-11 cursor-pointer items-center text-sm font-medium">
                Número mágico e rendimento
                <span className="sr-only"> de {asset.ticker}</span>
              </summary>
              <dl className="grid grid-cols-2 gap-3 pt-1 text-sm tabular-nums">
                <Field label="Você tem">
                  <Holding asset={asset} {...props} />
                </Field>
                <Field label="Rende por cota">
                  <Income asset={asset} {...props} />
                </Field>
                <Field label="Número mágico">
                  <Magic asset={asset} {...props} />
                </Field>
                <Field label="Próximo nível">
                  <Missing asset={asset} {...props} />
                </Field>
              </dl>
            </details>
          </li>
        ))}
      </ul>
      {props.assets.length > cards && (
        <div className="flex justify-center xl:hidden">
          <ShowMore remaining={props.assets.length - cards} onClick={() => setAll(true)} />
        </div>
      )}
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
                Próximo nível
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
            {props.assets.slice(0, lines).map((asset) => (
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
      {props.assets.length > lines && (
        <div className="hidden justify-center xl:flex">
          <ShowMore remaining={props.assets.length - lines} onClick={() => setAll(true)} />
        </div>
      )}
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
        <span className="text-muted text-xs">{classNameOf(asset)}</span>
      </span>
    </label>
  );
}

function Actions({ asset, onGoal, onDetail, row = false }: Cell & { row?: boolean }) {
  return (
    <div className={row ? "flex flex-wrap gap-2" : "flex flex-col items-end gap-1.5"}>
      <button
        type="button"
        onClick={() => onGoal(asset.ticker)}
        aria-label={`${asset.goal ? "Ajustar" : "Definir"} meta de ${asset.ticker}`}
        className={`${ROW_ACTION} whitespace-nowrap`}
      >
        {asset.goal ? "Ajustar meta" : "Definir meta"}
      </button>
      <button
        type="button"
        onClick={() => onDetail(asset.ticker)}
        aria-label={`Mês a mês de ${asset.ticker}`}
        className={`${ROW_ACTION} whitespace-nowrap`}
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
        <span className="text-muted font-sans text-sm font-normal"> cotas</span>
      </span>
      <Bar pct={view.progress_pct} done={isReached(view)} hidden={hidden} />
      {view.level !== null && !hidden && (
        <span className="text-muted text-xs">
          {view.level === 0
            ? "você está no nível 0: o rendimento ainda não compra 1 cota"
            : `você está no nível ${view.level}: ${levelMeaning(view.level, basis)}`}
        </span>
      )}
    </div>
  );
}

function Missing({ asset, basis, hidden }: Cell) {
  const view = asset.bases[basis];
  if (!view || view.magic_number === null || view.next_level === null) {
    return <span className="text-muted">—</span>;
  }
  return (
    <div className="flex flex-col gap-2">
      <Step step={view.next_level} asset={asset} hidden={hidden} />
      {view.round_level && <Step step={view.round_level} asset={asset} hidden={hidden} secondary />}
    </div>
  );
}

/** Quanto falta investir para um degrau: em R$ e em cotas. */
function Step({
  step,
  asset,
  hidden,
  secondary = false,
}: {
  step: MagicLevel;
  asset: MagicAsset;
  hidden: boolean;
  secondary?: boolean;
}) {
  // O alvo por extenso: "Nível 9 = 1.296 cotas"; embaixo, quanto falta investir.
  const name = hidden ? "Próximo nível" : `Nível ${step.level}`;
  return (
    <div className="flex flex-col">
      <span className={secondary ? "text-sm" : "font-medium"}>
        {secondary && <span className="text-muted font-normal">Marco redondo: </span>}
        {name}
        {step.level === 1 && !hidden && " (número mágico)"} ={" "}
        {formatQuantity(step.quantity, hidden)} cotas
      </span>
      <span className="text-muted text-xs">
        faltam {formatQuantity(step.missing_quantity, hidden)} cotas ·{" "}
        {formatMoney(step.missing_cost, asset.currency, hidden)}
      </span>
    </div>
  );
}

function Goal({ asset, basis, hidden }: Cell) {
  const goal = asset.goal;
  if (goal === null) return <AutoGoal asset={asset} basis={basis} hidden={hidden} />;
  const amount = (value: string) =>
    goal.kind === "value"
      ? formatMoney(value, asset.currency, hidden)
      : `${formatQuantity(value, hidden)} cotas`;
  const target = goal.active ?? goal.steps[goal.steps.length - 1]?.target ?? "0";
  return (
    <div className="flex flex-col gap-1">
      <span className="text-muted text-xs">Sua meta: {amount(target)}</span>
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

/** Sem meta manual, a meta é o próximo nível do número mágico. */
function AutoGoal({ asset, basis, hidden }: Pick<Cell, "asset" | "basis" | "hidden">) {
  const step = asset.bases[basis]?.next_level;
  if (!step) return <span className="text-muted">sem meta</span>;
  return (
    <div className="flex flex-col gap-1">
      <span className="text-muted text-xs">Meta automática</span>
      <span className="font-medium">
        {formatQuantity(step.quantity, hidden)} cotas
        <span className="text-muted font-normal">
          {" "}
          ({hidden ? "próximo nível" : `nível ${step.level}`})
        </span>
      </span>
      <Bar pct={step.progress_pct} done={false} hidden={hidden} />
      <span className="text-muted text-xs">
        você tem {formatQuantity(asset.quantity, hidden)} de {formatQuantity(step.quantity, hidden)}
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
        {formatShare(pct, hidden)}
      </span>
    </span>
  );
}
