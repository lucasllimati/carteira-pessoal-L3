"use client";

import { useId, useRef, useState } from "react";

import * as api from "@/lib/api";
import { repeatValues } from "@/lib/trade-repeat";
import type { TradeInput, TradeItem } from "@/lib/api";
import { tradeTotal } from "@/lib/edit-effect";
import { formatMoney, type CurrencyCode } from "@/lib/format";
import { autofillPrice, clearAutofill } from "@/lib/close-price";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";
import { brokerOptions, lastBroker } from "@/lib/brokers";
import type { BuyPrefill } from "@/lib/buy-link";
import { missingBuyTicker } from "@/lib/missing-buy";

import { ClosePriceHint } from "./close-price-hint";
import { TradeDelete } from "./trade-delete";

// Mantidos aqui porque 33 arquivos importam deste módulo; a fonte é o padrão em ./ui.
import { BTN_PRIMARY, BTN_SECONDARY, BTN_SELL, FIELD, LABEL } from "./ui";

export { FIELD, LABEL };
export const PRIMARY = BTN_PRIMARY;

/** Compra em verde e venda em vermelho: o lado errado salta aos olhos antes de salvar. */
const SIDE_ON: Record<api.TradeSide, string> = {
  buy: "bg-brand text-on-brand shadow-sm",
  sell: "bg-loss text-on-brand shadow-sm",
};
const NO_TRADES: TradeItem[] = [];

/** "1234.5" (API) → "1234,5" (campo). */
export function toField(value: string): string {
  return value.replace(".", ",");
}

type Values = {
  trade_date: string;
  ticker: string;
  side: api.TradeSide;
  quantity: string;
  unit_price: string;
  fees: string;
  currency: CurrencyCode;
  institution: string;
};

function initialValues(trade: TradeItem | null): Values {
  return {
    trade_date: trade?.trade_date ?? todayIso(),
    ticker: trade?.ticker ?? "",
    side: trade?.side ?? "buy",
    quantity: trade ? toField(trade.quantity) : "",
    unit_price: trade ? toField(trade.unit_price) : "",
    fees: trade && trade.fees !== "0.00" ? toField(trade.fees) : "",
    currency: trade?.currency ?? "BRL",
    institution: trade?.institution ?? "",
  };
}

function prefilled(prefill: BuyPrefill): Partial<Values> {
  return {
    ticker: prefill.ticker,
    side: prefill.side ?? "buy",
    ...(prefill.date === undefined ? {} : { trade_date: prefill.date }),
    ...(prefill.quantity ? { quantity: toField(prefill.quantity) } : {}),
    ...(prefill.unitPrice ? { unit_price: toField(prefill.unitPrice) } : {}),
    ...(prefill.currency ? { currency: prefill.currency } : {}),
  };
}

function toInput(values: Values): TradeInput | string {
  const ticker = values.ticker.trim().toUpperCase();
  if (!ticker) return "Informe o código do ativo, como ITSA4 ou VOO.";
  if (!values.trade_date) return "Informe a data da compra ou venda.";
  const quantity = parseDecimalInput(values.quantity, 10);
  if (quantity === null || /^0(\.0*)?$/.test(quantity))
    return `Informe uma quantidade maior que zero (${DECIMAL_HINT}).`;
  const unitPrice = parseDecimalInput(values.unit_price, 8);
  if (unitPrice === null) return `Informe o preço por unidade (${DECIMAL_HINT}).`;
  const fees = values.fees.trim() === "" ? "0" : parseDecimalInput(values.fees, 2);
  if (fees === null) return "Custos: use um valor como 4,90 (até 2 casas).";
  const institution = values.institution.trim() || null;
  return { ...values, ticker, quantity, unit_price: unitPrice, fees, institution };
}

/** Novo lançamento ou correção de um salvo (manual ou do arquivo). Com `template`, um
 * novo lançamento que repete aquele (`repeatValues`: data de hoje, preço sugerido pelo
 * fechamento). Erros da API aparecem no próprio formulário; a venda maior que a posição
 * pode ser gravada assim mesmo, para corrigir depois (a central cobra o que falta). */
export function TradeForm({
  trade,
  template = null,
  prefill = null,
  trades = NO_TRADES,
  onSaved,
  onDeleted,
}: {
  trade: TradeItem | null;
  template?: TradeItem | null;
  /** Nova compra já preenchida pela URL (`lib/buy-link.ts`): a compra que faltou na
   * importação (só o ativo) ou a sugerida pelo plano de aporte (quantidade e preço). */
  prefill?: BuyPrefill | null;
  /** Os lançamentos da carteira, para sugerir as corretoras que a pessoa já usa. */
  trades?: TradeItem[];
  /** Recebe o que foi gravado (a tela diz o que mudou dali para frente). */
  onSaved: (input: TradeInput) => Promise<void> | void;
  /** Ao corrigir um lançamento salvo: oferece "Excluir lançamento" e avisa depois. */
  onDeleted?: () => Promise<void> | void;
}) {
  const id = useId();
  const [values, setValues] = useState<Values>(() =>
    trade === null && template !== null
      ? repeatValues(template, todayIso())
      : { ...initialValues(trade), ...(trade === null && prefill ? prefilled(prefill) : {}) },
  );
  const [error, setError] = useState<string | null>(null);
  // A API recusou porque uma venda fica maior que a posição: oferece gravar assim mesmo.
  const [oversold, setOversold] = useState(false);
  const [busy, setBusy] = useState(false);
  const set = (key: keyof Values) => (event: { target: { value: string } }) => {
    setOversold(false);
    setValues((current) => ({ ...current, [key]: event.target.value }));
  };
  // O que a sugestão de fechamento pôs no preço por último: se a pessoa não mexeu, uma
  // nova data troca a sugestão; se digitou outro preço, ele fica.
  const lastFilled = useRef("");
  const suggestPrice = (close: string) => {
    if (trade) return; // editando um lançamento salvo: só mostra, não troca o preço
    const field = toField(close);
    setValues((current) => {
      const next = autofillPrice(current.unit_price, lastFilled.current, field);
      if (next === null) return current;
      lastFilled.current = next;
      return { ...current, unit_price: next };
    });
  };
  const clearPrice = () => {
    if (trade) return;
    setValues((current) => {
      const next = clearAutofill(current.unit_price, lastFilled.current);
      if (next === null) return current;
      lastFilled.current = "";
      return { ...current, unit_price: next };
    });
  };
  // "Usar este preço" é escolha da pessoa: conta como digitado (nunca é limpo nem trocado).
  const usePrice = (close: string) => {
    lastFilled.current = "";
    setValues((current) => ({ ...current, unit_price: toField(close) }));
  };

  async function save(acceptShortfall: boolean) {
    const input = toInput(values);
    setOversold(false);
    if (typeof input === "string") {
      setError(input);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const body = { ...input, accept_shortfall: acceptShortfall };
      if (trade) await api.updateTrade(trade.id, body);
      else await api.createTrade(body);
      await onSaved(input);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Não foi possível salvar.";
      setError(message);
      setOversold(missingBuyTicker(message) !== null);
    } finally {
      setBusy(false);
    }
  }

  // O total à vista antes de salvar: um zero a mais aparece aqui, não na Visão geral.
  const typed = toInput(values);
  const total = typeof typed === "string" ? null : tradeTotal(typed.quantity, typed.unit_price);
  const before = trade ? tradeTotal(trade.quantity, trade.unit_price) : null;
  const selling = values.side === "sell";
  const usual = lastBroker(trades, values.ticker);

  return (
    <div className="flex flex-col gap-4">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void save(false);
        }}
        className="flex flex-col gap-4"
        noValidate
      >
        <fieldset className="flex flex-col gap-1.5">
          <legend className="mb-1.5 text-sm font-medium">Operação</legend>
          <div className="bg-mist grid grid-cols-2 rounded-full p-1 text-sm font-semibold">
            {(["buy", "sell"] as const).map((side) => (
              <label
                key={side}
                className={`has-focus-visible:outline-brand cursor-pointer rounded-full px-4 py-2 text-center has-focus-visible:outline-2 ${
                  values.side === side ? SIDE_ON[side] : "text-muted"
                }`}
              >
                <input
                  type="radio"
                  name={`${id}-side`}
                  value={side}
                  checked={values.side === side}
                  onChange={set("side")}
                  className="sr-only"
                />
                {side === "buy" ? "Compra" : "Venda"}
              </label>
            ))}
          </div>
          {selling && (
            <p className="text-loss text-sm font-medium">
              Você está lançando uma venda: a quantidade sai da carteira.
            </p>
          )}
        </fieldset>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className={LABEL}>
            Ativo
            <input
              value={values.ticker}
              onChange={set("ticker")}
              placeholder="ITSA4"
              autoCapitalize="characters"
              maxLength={12}
              className={`${FIELD} uppercase`}
            />
          </label>
          <label className={LABEL}>
            Data
            <input
              type="date"
              value={values.trade_date}
              onChange={set("trade_date")}
              className={FIELD}
            />
          </label>
          <label className={LABEL}>
            Quantidade
            <input
              inputMode="decimal"
              value={values.quantity}
              onChange={set("quantity")}
              placeholder="100"
              className={FIELD}
            />
          </label>
          <label className={LABEL}>
            Preço por unidade
            <input
              inputMode="decimal"
              value={values.unit_price}
              onChange={set("unit_price")}
              placeholder="10,50"
              className={FIELD}
            />
          </label>
          <ClosePriceHint
            ticker={values.ticker}
            date={values.trade_date}
            currency={values.currency}
            onSuggest={suggestPrice}
            onClear={clearPrice}
            onUse={usePrice}
          />
          <label className={LABEL}>
            Custos (corretagem e taxas)
            <input
              inputMode="decimal"
              value={values.fees}
              onChange={set("fees")}
              placeholder="0,00"
              className={FIELD}
            />
          </label>
          <label className={LABEL}>
            Moeda
            <select value={values.currency} onChange={set("currency")} className={FIELD}>
              <option value="BRL">Real (R$)</option>
              <option value="USD">Dólar (US$)</option>
            </select>
          </label>
          <div className="flex flex-col gap-1.5 sm:col-span-2">
            <label className={LABEL}>
              Corretora (opcional)
              <input
                value={values.institution}
                onChange={set("institution")}
                list={`${id}-corretoras`}
                placeholder="XP, BTG Pactual, Avenue…"
                maxLength={80}
                className={FIELD}
              />
            </label>
            <datalist id={`${id}-corretoras`}>
              {brokerOptions(trades).map((name) => (
                <option key={name} value={name} />
              ))}
            </datalist>
            {usual !== null && values.institution.trim() === "" && (
              <button
                type="button"
                onClick={() => setValues((current) => ({ ...current, institution: usual }))}
                className="text-brand focus-visible:outline-brand inline-flex min-h-11 items-center self-start rounded-sm text-sm font-semibold hover:underline focus-visible:outline-2 sm:min-h-8"
              >
                Usar {usual}, a última de {values.ticker.trim().toUpperCase()}
              </button>
            )}
          </div>
        </div>
        {total !== null && (
          <p className="text-sm">
            Total sem custos:{" "}
            <span className="font-semibold tabular-nums">
              {formatMoney(total, values.currency)}
            </span>
            {trade && before !== null && before !== total && (
              <span className="text-muted tabular-nums">
                {" "}
                (antes: {formatMoney(before, trade.currency)})
              </span>
            )}
          </p>
        )}
        {trade?.source === "import" && <ImportedNote fileName={trade.import_file_name} />}
        {trade?.is_settlement_date && (
          <p className="text-muted text-sm">
            A data é a da liquidação (extrato de Movimentação), uma estimativa do pregão. Se mudar a
            data, ela passa a valer como data do pregão no imposto.
          </p>
        )}
        <p role="status" className="text-loss text-sm empty:hidden">
          {error}
        </p>
        {oversold && (
          <div className="bg-warn-bg text-warn-ink flex flex-col items-start gap-3 rounded-xl p-3 text-sm">
            <p>
              Falta uma compra, bonificação ou desdobramento antes dessa data, ou a quantidade está
              a mais. Dá para lançar assim mesmo: o resultado da venda fica incompleto e
              &quot;Ativos para conferir&quot; lembra você até fechar.
            </p>
            <button
              type="button"
              disabled={busy}
              onClick={() => void save(true)}
              className={BTN_SECONDARY}
            >
              {trade ? "Salvar" : "Lançar"} assim mesmo e corrigir depois
            </button>
          </div>
        )}
        <button
          type="submit"
          disabled={busy}
          className={`${selling ? BTN_SELL : PRIMARY} self-start`}
        >
          {busy
            ? "Salvando…"
            : trade
              ? "Salvar alterações"
              : selling
                ? "Adicionar venda"
                : "Adicionar compra"}
        </button>
      </form>
      {trade && onDeleted && <TradeDelete trade={trade} onDeleted={onDeleted} />}
    </div>
  );
}

/** Aviso ao corrigir uma linha que veio de arquivo (lançamento ou provento). */
export function ImportedNote({ fileName }: { fileName: string | null }) {
  return (
    <p className="bg-mist text-muted rounded-lg px-3 py-2 text-sm">
      Veio de {fileName ?? "um arquivo importado"}. A correção vale mesmo se você importar o arquivo
      de novo; desfazer a importação apaga esta linha.
    </p>
  );
}
