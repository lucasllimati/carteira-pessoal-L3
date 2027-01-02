"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { MoneyInput, PercentInput } from "@/components/number-input";
import * as api from "@/lib/api";
import type { ClassSlice, CustomClass, PlanItem } from "@/lib/api";
import { buyHref, opensPlan } from "@/lib/buy-link";
import { classKey, classNameOf, classOptions } from "@/lib/class-key";
import { classWhere } from "@/lib/where-money";
import { savedTargets, splitTargets } from "@/lib/class-targets";
import { CLASS_LABEL, CLASSES_BY_CURRENCY, targetsError } from "@/lib/classes";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatPercent, formatQuantity, toChartNumber } from "@/lib/format";
import { parseDecimalInput } from "@/lib/forms";
import { targetGap } from "@/lib/rebalance";

import { CurrencySwitch } from "./currency-switch";
import { CustomClassManager } from "./custom-classes";
import { Modal } from "./modal";
import { usePortfolio } from "./portfolio-provider";
import { WhereLine } from "./where-card";
import { FIELD, LABEL, PRIMARY } from "./trade-form";
import { BTN_LINK, BTN_SECONDARY, CARD } from "./ui";

const percent = (value: string) => formatPercent(value).replace("+", "");

/**
 * Alocação por classe numa moeda: barra com a % atual e um traço na meta (quando há).
 * A diferença aparece em pontos percentuais, com sinal; cor só reforça o texto.
 */
export function ClassAllocation({
  slices,
  hidden,
  custom = [],
  currency: only = null,
  whole,
}: {
  slices: ClassSlice[];
  hidden: boolean;
  /** Classes criadas pela pessoa. */
  custom?: CustomClass[];
  /** O filtro da tela; `null` = as duas moedas, cada uma com as suas metas. */
  currency?: CurrencyCode | null;
  /** Em "Tudo": as classes das duas moedas somadas em reais, numa lista só. */
  whole?: ClassSlice[];
}) {
  const currencies = useMemo(
    () =>
      [...new Set(slices.map((s) => s.currency))].filter((c) => only === null || c === only).sort(),
    [slices, only],
  );
  const [dialog, setDialog] = useState<"targets" | "plan" | null>(null);
  // Os pesos-alvo trocam de moeda na própria janela, mesmo sem nada investido nela.
  const [targetCurrency, setTargetCurrency] = useState<CurrencyCode>("BRL");
  const withTargets = currencies.filter((c) =>
    slices.some((s) => s.currency === c && s.target_pct !== null),
  );
  const firstPlan = withTargets[0] ?? null;
  const [chosenPlan, setPlanCurrency] = useState<CurrencyCode | null>(null);
  const planCurrency = chosenPlan ?? firstPlan ?? "BRL";

  // "Registrar aporte do mês" (/carteira?aporte=1): já abre o plano, se há metas. A URL
  // volta a /carteira para fechar e recarregar não abrir de novo.
  useEffect(() => {
    if (!opensPlan(window.location.search)) return;
    window.history.replaceState(null, "", window.location.pathname);

    // eslint-disable-next-line react-hooks/set-state-in-effect -- reage à URL de entrada
    if (firstPlan !== null) setDialog("plan");
  }, [firstPlan]);

  if (currencies.length === 0) return null;
  const together = currencies.length > 1 ? whole : undefined;

  return (
    <section aria-labelledby="por-classe" className={CARD}>
      <div>
        <h2 id="por-classe" className="font-display text-lg font-semibold">
          Alocação por classe
        </h2>
        <p className="text-muted text-sm">
          {withTargets.length > 0
            ? together
              ? "Em reais, sobre a carteira inteira. O traço é a meta: passe o mouse ou toque para ver a diferença."
              : "O traço marca o seu peso-alvo."
            : "Defina o peso-alvo de cada classe para saber onde aportar."}
        </p>
      </div>
      {together && (
        <>
          <ol className="@container flex flex-col gap-3.5">
            {classWhere(together, slices).map((row) => (
              <WhereLine key={row.key} row={row} currency="BRL" hidden={hidden} />
            ))}
          </ol>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => setDialog("targets")} className={BTN_SECONDARY}>
              {withTargets.length > 0 ? "Ajustar pesos-alvo" : "Definir pesos-alvo"}
            </button>
            <button
              type="button"
              onClick={() => setDialog("plan")}
              disabled={withTargets.length === 0}
              title={withTargets.length > 0 ? undefined : "Defina os pesos-alvo primeiro"}
              className={`${PRIMARY} disabled:cursor-not-allowed`}
            >
              Planejar aporte
            </button>
          </div>
        </>
      )}
      {(together ? [] : currencies).map((currency) => {
        const hasTargets = withTargets.includes(currency);
        const suffix =
          currencies.length > 1 ? (currency === "BRL" ? " em reais" : " em dólares") : "";
        return (
          <div key={currency} className="flex flex-col gap-4">
            {suffix && (
              <h3 className="font-semibold">{currency === "BRL" ? "Em reais" : "Em dólares"}</h3>
            )}
            <ul className="flex flex-col gap-4">
              {slices
                .filter((s) => s.currency === currency)
                .map((slice) => (
                  <ClassRow key={classKey(slice)} slice={slice} hidden={hidden} />
                ))}
            </ul>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => {
                  setTargetCurrency(currency);
                  setDialog("targets");
                }}
                className={BTN_SECONDARY}
              >
                {hasTargets ? "Ajustar pesos-alvo" : "Definir pesos-alvo"}
                {suffix && <span className="sr-only">{suffix}</span>}
              </button>
              <button
                type="button"
                onClick={() => {
                  setPlanCurrency(currency);
                  setDialog("plan");
                }}
                disabled={!hasTargets}
                title={hasTargets ? undefined : "Defina os pesos-alvo primeiro"}
                className={`${PRIMARY} disabled:cursor-not-allowed`}
              >
                Planejar aporte
                {suffix && <span className="sr-only">{suffix}</span>}
              </button>
            </div>
          </div>
        );
      })}
      <Modal
        open={dialog === "targets"}
        onClose={() => setDialog(null)}
        title={`Peso-alvo de cada classe em ${targetCurrency === "BRL" ? "reais" : "dólares"}`}
      >
        <div>
          <CurrencySwitch
            options={["BRL", "USD"]}
            value={targetCurrency}
            onChange={setTargetCurrency}
            tone="surface"
          />
        </div>
        <TargetsForm
          key={targetCurrency}
          currency={targetCurrency}
          slices={slices}
          custom={custom}
          onSaved={() => setDialog(null)}
        />
      </Modal>
      <Modal
        open={dialog === "plan"}
        onClose={() => setDialog(null)}
        title={`Planejar aporte em ${planCurrency === "BRL" ? "reais" : "dólares"}`}
      >
        {withTargets.length > 1 && (
          <div>
            <CurrencySwitch
              options={withTargets}
              value={planCurrency}
              onChange={setPlanCurrency}
              tone="surface"
            />
          </div>
        )}
        <PlanForm key={planCurrency} currency={planCurrency} hidden={hidden} />
      </Modal>
    </section>
  );
}

function ClassRow({ slice, hidden }: { slice: ClassSlice; hidden: boolean }) {
  const current = toChartNumber(slice.weight_pct);
  const target = slice.target_pct === null ? null : toChartNumber(slice.target_pct);
  const gap = target === null ? null : current - target;
  const money = targetGap(slice.target_gap);
  return (
    <li className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span className="font-semibold">
          {classNameOf(slice)}
          <span className="text-muted ml-2 font-normal">
            {slice.positions} {slice.positions === 1 ? "ativo" : "ativos"}
          </span>
        </span>
        <span className="tabular-nums">
          {formatMoney(slice.current_value, slice.currency, hidden)}
        </span>
      </div>
      <div className="relative">
        <span aria-hidden="true" className="bg-mist block h-2.5 overflow-hidden rounded-full">
          <span
            className="bg-chart block h-full rounded-full"
            style={{ width: `${Math.min(current, 100)}%` }}
          />
        </span>
        {target !== null && (
          <span
            aria-hidden="true"
            className="bg-ink absolute -top-1 h-4.5 w-0.5 rounded-full"
            style={{ left: `calc(${Math.min(target, 100)}% - 1px)` }}
          />
        )}
      </div>
      <p className="text-muted flex justify-between text-xs tabular-nums">
        <span>
          {percent(slice.weight_pct)} hoje
          {slice.target_pct !== null && `, meta ${percent(slice.target_pct)}`}
        </span>
        {gap !== null && Math.abs(gap) >= 0.05 && (
          <span className={gap > 0 ? "text-accent-ink" : "text-brand"}>
            {gap > 0 ? "acima da meta" : "abaixo da meta"}{" "}
            {Math.abs(gap).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} p.p.
            {money !== null && money.kind !== "on_target" && (
              <>
                {" · "}
                {money.kind === "missing" ? "faltam " : "sobram "}
                {formatMoney(money.amount, slice.currency, hidden)}
              </>
            )}
          </span>
        )}
      </p>
    </li>
  );
}

/** Onde estão as classes que não aparecem nesta moeda. */
const OTHER_CURRENCY: Record<CurrencyCode, string> = {
  BRL: `${onlyIn("USD", "BRL")} ficam em Dólares, no botão acima.`,
  USD: `${onlyIn("BRL", "USD")} ficam em Reais, no botão acima.`,
};

function onlyIn(here: CurrencyCode, there: CurrencyCode): string {
  const names = CLASSES_BY_CURRENCY[here]
    .filter((c) => !CLASSES_BY_CURRENCY[there].includes(c))
    .map((c) => CLASS_LABEL[c]);
  return `${names.slice(0, -1).join(", ")} e ${names.at(-1)}`;
}

function TargetsForm({
  currency,
  slices,
  custom,
  onSaved,
}: {
  currency: CurrencyCode;
  slices: ClassSlice[];
  custom: CustomClass[];
  onSaved: () => void;
}) {
  const { refresh } = usePortfolio();
  const classes = classOptions(currency, custom);
  const saved = savedTargets(currency, slices, custom);
  // Só o que a pessoa digitou: criar ou apagar uma classe aqui não perde os outros campos.
  const [typed, setTyped] = useState<Record<string, string>>({});
  const values = Object.fromEntries(
    classes.map((c) => [classKey(c), typed[classKey(c)] ?? saved[classKey(c)]]),
  );
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const problem = targetsError(values);
  const empty = Object.values(values).every((text) => !text?.trim());
  const hadTargets = Object.values(saved).some((text) => text?.trim());

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (problem || (empty && !hadTargets)) return;
    setBusy(true);
    setError(null);
    try {
      const input = splitTargets(values, custom);
      await api.setTargets(currency, input.targets, input.custom);
      await refresh();
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <form onSubmit={(event) => void save(event)} className="flex flex-col gap-4" noValidate>
        <p className="text-muted text-sm">
          Quanto de cada classe você quer ter, em %. Deixe vazio o que não quer na carteira. A soma
          precisa dar 100%.
        </p>
        <p className="text-muted text-sm">
          Reais e dólares têm metas separadas. {OTHER_CURRENCY[currency]}
        </p>
        <div className="grid grid-cols-2 gap-3">
          {classes.map((of) => (
            <label key={classKey(of)} className={`${LABEL} min-w-0`}>
              <span className="break-words">{classNameOf(of)}</span>
              <span className="relative">
                <PercentInput
                  value={values[classKey(of)]}
                  onChange={(event) =>
                    setTyped((current) => ({ ...current, [classKey(of)]: event.target.value }))
                  }
                  className={`${FIELD} pr-8`}
                />
                <span
                  aria-hidden="true"
                  className="text-muted absolute top-1/2 right-3 -translate-y-1/2 text-sm"
                >
                  %
                </span>
              </span>
            </label>
          ))}
        </div>
        <p role="status" className={`text-sm ${problem ? "text-accent-ink" : "text-brand"}`}>
          {problem ??
            (empty
              ? hadTargets
                ? "Sem pesos-alvo: salvar apaga os que existem."
                : "Preencha o peso-alvo de pelo menos uma classe."
              : "Soma 100%. Pronto para salvar.")}
        </p>
        {error && (
          <p role="alert" className="text-loss text-sm">
            {error}
          </p>
        )}
        <button
          type="submit"
          disabled={busy || problem !== null || (empty && !hadTargets)}
          className={`${PRIMARY} self-start`}
        >
          {busy ? "Salvando…" : "Salvar pesos-alvo"}
        </button>
      </form>
      <CustomClassManager currency={currency} custom={custom} />
    </>
  );
}

function PlanForm({ currency, hidden }: { currency: CurrencyCode; hidden: boolean }) {
  const { quotes } = usePortfolio();
  const [amount, setAmount] = useState("");
  const [items, setItems] = useState<PlanItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function plan(event: React.FormEvent) {
    event.preventDefault();
    const value = parseDecimalInput(amount, 2);
    if (value === null || /^0(\.0*)?$/.test(value)) {
      setError("Informe quanto vai aportar, como 1.000,00.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const result = await api.planContribution(currency, value, quotes);
      setItems(result.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível calcular.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void plan(event)} className="flex flex-col gap-4" noValidate>
      <p className="text-muted text-sm">
        O aporte vai para as classes que estão abaixo da meta, na proporção do que falta para cada
        uma. Com peso-alvo por ativo, o valor da classe é dividido entre os ativos do mesmo jeito,
        sem os que estão acima do preço teto. Em cada classe, vem antes quem tem a sua maior nota na
        lista de acompanhamento; a nota não muda o valor. Ninguém precisa vender nada.
      </p>
      <div className="flex flex-wrap items-end gap-3">
        <label className={`${LABEL} min-w-40 flex-1`}>
          Quanto vou aportar
          <MoneyInput
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            placeholder="1.000,00"
            className={FIELD}
          />
        </label>
        <button type="submit" disabled={busy} className={PRIMARY}>
          {busy ? "Calculando…" : "Calcular"}
        </button>
      </div>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      {items && (
        <ul
          className="divide-line flex flex-col divide-y"
          aria-label="Sugestão de aporte por classe"
        >
          {items.map((item) => (
            <li key={classKey(item)} className="flex flex-col gap-2 py-2.5 text-sm">
              <div className="flex items-center justify-between gap-3">
                <span>
                  <span className="font-semibold">{classNameOf(item)}</span>
                  <span className="text-muted ml-2 tabular-nums">
                    fica com {percent(item.after_pct)} (meta {percent(item.target_pct)})
                  </span>
                </span>
                <span
                  className={`font-semibold tabular-nums ${toChartNumber(item.amount) > 0 ? "text-brand" : "text-muted"}`}
                >
                  {formatMoney(item.amount, currency, hidden)}
                </span>
              </div>
              {item.over_class_limit && (
                <p className="text-warn-ink text-xs">
                  Passa do seu limite de concentração por classe (a conta do aporte não muda).
                </p>
              )}
              <PlanTickers item={item} currency={currency} hidden={hidden} quotes={quotes} />
            </li>
          ))}
        </ul>
      )}
    </form>
  );
}

/** 2º nível do plano: quanto vai para cada ativo da classe e as cotas que cabem. */
export function PlanTickers({
  item,
  currency,
  hidden,
  quotes,
}: {
  item: PlanItem;
  currency: CurrencyCode;
  hidden: boolean;
  quotes: boolean;
}) {
  if (toChartNumber(item.amount) <= 0) return null;
  if (!item.has_ticker_targets) {
    return (
      <p className="text-muted text-xs">
        Para dividir entre os ativos, defina o peso-alvo dos ativos em Balanceamento.
      </p>
    );
  }
  return (
    <div className="bg-mist/50 flex flex-col gap-1.5 rounded-xl p-3">
      {item.tickers.length > 0 ? (
        <ul className="flex flex-col gap-1" aria-label={`Ativos de ${classNameOf(item)}`}>
          {item.tickers.map((ticker) => (
            <li key={ticker.ticker} className="flex items-baseline justify-between gap-3">
              <span>
                <span className="font-medium">{ticker.ticker}</span>
                {ticker.priority != null && (
                  <span className="border-line ml-2 rounded-full border px-2 py-0.5 text-xs">
                    nota {ticker.priority}
                  </span>
                )}
                {ticker.quantity !== null && ticker.price !== null && (
                  <span className="text-muted ml-2 text-xs tabular-nums">
                    {ticker.quantity === "0"
                      ? `menos de 1 cota a ${formatMoney(ticker.price, currency, hidden)}`
                      : `≈ ${formatQuantity(ticker.quantity, hidden)} ${ticker.quantity === "1" ? "cota" : "cotas"} a ${formatMoney(ticker.price, currency, hidden)}`}
                  </span>
                )}
              </span>
              <span className="flex items-baseline gap-3">
                <span className="tabular-nums">{formatMoney(ticker.amount, currency, hidden)}</span>
                {/* Com cotas sugeridas, a compra vai preenchida; sem cotações, só o ativo. */}
                <Link
                  href={buyHref({
                    ticker: ticker.ticker,
                    quantity: ticker.quantity === "0" ? null : ticker.quantity,
                    price: ticker.quantity === "0" ? null : ticker.price,
                    currency,
                  })}
                  className={BTN_LINK}
                  aria-label={`Lançar a compra de ${ticker.ticker}`}
                >
                  Lançar
                </Link>
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-muted text-xs">
          {item.above_ceiling.length > 0 ||
          item.unpriced.length > 0 ||
          item.over_asset_limit.length > 0
            ? "Nenhum ativo com meta pode receber agora: o valor fica para a classe."
            : "As metas dos ativos desta classe estão em 0%: o valor fica para a classe."}
        </p>
      )}
      {item.above_ceiling.length > 0 && (
        <p className="text-muted text-xs">
          Fora por estar acima do preço teto: {item.above_ceiling.join(", ")}.
        </p>
      )}
      {item.unpriced.length > 0 && (
        <p className="text-muted text-xs">
          Fora por estar sem cotação agora (têm preço teto): {item.unpriced.join(", ")}.
        </p>
      )}
      {item.over_asset_limit.length > 0 && (
        <p className="text-warn-ink text-xs">
          Fora por já ter passado do seu limite por ativo (comprar mais concentra a carteira):{" "}
          {item.over_asset_limit.join(", ")}.
        </p>
      )}
      {!quotes && (
        <p className="text-muted text-xs">
          Sem cotações, o preço teto não entra na conta e não dá para sugerir cotas.
        </p>
      )}
    </div>
  );
}
