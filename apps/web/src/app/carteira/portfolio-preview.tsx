"use client";

import { useEffect, useRef, useState } from "react";

import {
  ApiError,
  type CurrencySummary,
  type PortfolioPreview as Preview,
  previewPortfolio,
  TEMPLATE_URL,
} from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatDate, formatMoney, formatPercent, formatQuantity, isNegative } from "@/lib/format";

type State =
  | { kind: "idle" }
  | { kind: "loading"; fileName: string }
  | { kind: "error"; message: string }
  | { kind: "done"; fileName: string; data: Preview };

const SOURCE_LABEL: Record<Preview["source"], string> = {
  template_csv: "modelo CSV",
  b3_negociacao: "Excel de Negociação da B3",
};

// Só a preferência de interface fica no navegador (nunca dados da carteira).
const QUOTES_PREFERENCE_KEY = "carteira:quotes-opt-in";

function readQuotesPreference(): boolean {
  try {
    return window.localStorage.getItem(QUOTES_PREFERENCE_KEY) === "1";
  } catch {
    return false;
  }
}

function saveQuotesPreference(enabled: boolean): void {
  try {
    window.localStorage.setItem(QUOTES_PREFERENCE_KEY, enabled ? "1" : "0");
  } catch {
    // modo privado/armazenamento bloqueado: segue sem lembrar a escolha
  }
}

export function PortfolioPreview() {
  const [state, setState] = useState<State>({ kind: "idle" });
  const [hidden, setHidden] = useState(false);
  const [quotes, setQuotes] = useState(false);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const lastFile = useRef<File | null>(null);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- preferência lida após montar (evita divergência com o HTML do servidor)
    setQuotes(readQuotesPreference());
  }, []);

  async function run(file: File, withQuotes: boolean) {
    lastFile.current = file;
    setState({ kind: "loading", fileName: file.name });
    try {
      const data = await previewPortfolio(file, { quotes: withQuotes });
      setState({ kind: "done", fileName: file.name, data });
    } catch (error) {
      const message =
        error instanceof ApiError ? error.message : "Erro inesperado ao ler o arquivo.";
      setState({ kind: "error", message });
    } finally {
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  function handleFile(file: File | undefined) {
    if (file) void run(file, quotes);
  }

  function toggleQuotes(enabled: boolean) {
    setQuotes(enabled);
    saveQuotesPreference(enabled);
    if (lastFile.current) void run(lastFile.current, enabled);
  }

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">Minha carteira</h1>
          <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
            Envie seus lançamentos e veja posições, preço médio, valor de mercado e vendas. Nada é
            gravado.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setHidden((value) => !value)}
          aria-pressed={hidden}
          className="rounded-md border border-zinc-300 px-3 py-2 text-sm font-medium hover:bg-zinc-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-600 dark:border-zinc-700 dark:hover:bg-zinc-800"
        >
          {hidden ? "Mostrar valores" : "Ocultar valores"}
        </button>
      </header>

      <section aria-label="Enviar arquivo" className="flex flex-col gap-3">
        <label
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            handleFile(event.dataTransfer.files[0]);
          }}
          className={`flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors focus-within:outline-2 focus-within:outline-emerald-600 ${
            dragging
              ? "border-emerald-500 bg-emerald-50 dark:bg-emerald-950/30"
              : "border-zinc-300 hover:border-zinc-400 dark:border-zinc-700"
          }`}
        >
          <span className="text-base font-medium">
            Arraste o arquivo aqui ou clique para escolher
          </span>
          <span className="text-sm text-zinc-600 dark:text-zinc-400">
            Modelo CSV (.csv) ou Excel de Negociação da Área do Investidor B3 (.xlsx), até 2 MB
          </span>
          <input
            ref={inputRef}
            type="file"
            accept=".csv,.txt,.xlsx"
            className="sr-only"
            onChange={(event) => handleFile(event.target.files?.[0])}
          />
        </label>

        <label className="flex items-start gap-3 rounded-lg border border-zinc-200 p-3 text-sm dark:border-zinc-800">
          <input
            type="checkbox"
            checked={quotes}
            onChange={(event) => toggleQuotes(event.target.checked)}
            className="mt-0.5 size-4 accent-emerald-700"
          />
          <span>
            <span className="font-medium">Buscar cotações atuais</span>
            <span className="block text-zinc-600 dark:text-zinc-400">
              Mostra valor de mercado e rentabilidade. Envia ao Yahoo Finance{" "}
              <strong>apenas os códigos dos ativos</strong> (sem quantidades nem valores).
            </span>
          </span>
        </label>

        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          Não tem planilha?{" "}
          <a
            href={TEMPLATE_URL}
            className="font-medium text-emerald-700 underline dark:text-emerald-400"
          >
            Baixe o modelo CSV
          </a>{" "}
          e preencha (uma linha por compra ou venda).
        </p>
      </section>

      <div aria-live="polite">
        {state.kind === "idle" && <EmptyState />}
        {state.kind === "loading" && (
          <p className="animate-pulse text-sm text-zinc-600 dark:text-zinc-400">
            Calculando a carteira de {state.fileName}
            {quotes ? " e buscando cotações" : ""}…
          </p>
        )}
        {state.kind === "error" && (
          <div
            role="alert"
            className="rounded-lg border border-red-300 bg-red-50 p-4 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/40 dark:text-red-200"
          >
            <p className="font-medium">Não foi possível calcular a carteira.</p>
            <p className="mt-1">{state.message}</p>
          </div>
        )}
        {state.kind === "done" && (
          <Result fileName={state.fileName} data={state.data} hidden={hidden} />
        )}
      </div>
    </div>
  );
}

function EmptyState() {
  return (
    <div className="rounded-lg bg-zinc-50 p-6 text-sm text-zinc-700 dark:bg-zinc-900 dark:text-zinc-300">
      <p className="font-medium">Como exportar da B3</p>
      <ol className="mt-2 list-decimal space-y-1 pl-5">
        <li>Entre na Área do Investidor (investidor.b3.com.br).</li>
        <li>Extratos → Negociação → escolha o período desde a primeira compra.</li>
        <li>Baixe em Excel e envie aqui.</li>
      </ol>
      <p className="mt-3 text-zinc-600 dark:text-zinc-400">
        A B3 não informa corretagem; para incluí-la, use o modelo CSV.
      </p>
    </div>
  );
}

function latestQuoteTime(data: Preview): string | null {
  const times = data.positions.map((p) => p.quote_as_of).filter((t): t is string => t !== null);
  if (times.length === 0) return null;
  const latest = times.reduce((a, b) => (a > b ? a : b));
  return new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" }).format(
    new Date(latest),
  );
}

function Result({ fileName, data, hidden }: { fileName: string; data: Preview; hidden: boolean }) {
  const showMarket = data.quotes_requested;
  const quoteTime = latestQuoteTime(data);
  return (
    <div className="flex flex-col gap-8">
      <p className="text-sm text-zinc-600 dark:text-zinc-400">
        {data.trades_read} lançamentos lidos de <strong>{fileName}</strong> (
        {SOURCE_LABEL[data.source]}).
        {showMarket && quoteTime && ` Cotações de ${quoteTime} (Yahoo Finance, podem ter atraso).`}
      </p>

      {data.errors.length > 0 && (
        <details
          className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200"
          open
        >
          <summary className="cursor-pointer font-medium">
            {data.errors.length} linha(s) ignorada(s); o restante foi calculado
          </summary>
          <ul className="mt-2 space-y-1">
            {data.errors.map((error) => (
              <li key={`${error.line}-${error.message}`}>
                {error.line > 0 ? `Linha ${error.line}: ` : ""}
                {error.message}
              </li>
            ))}
          </ul>
        </details>
      )}

      <section aria-label="Resumo" className="grid gap-4 sm:grid-cols-2">
        {data.summary.map((item) => (
          <SummaryCard key={item.currency} item={item} hidden={hidden} showMarket={showMarket} />
        ))}
      </section>

      <section aria-labelledby="posicoes">
        <h2 id="posicoes" className="text-lg font-semibold">
          Posições ({data.positions.length})
        </h2>
        {data.positions.length === 0 ? (
          <p className="mt-2 text-sm text-zinc-600 dark:text-zinc-400">Nenhuma posição aberta.</p>
        ) : (
          <div className="mt-3 overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
            <table className="w-full min-w-[36rem] text-sm">
              <thead className="bg-zinc-50 text-left text-zinc-600 dark:bg-zinc-900 dark:text-zinc-400">
                <tr>
                  <th scope="col" className="px-4 py-2 font-medium">
                    Ativo
                  </th>
                  <th scope="col" className="px-4 py-2 text-right font-medium">
                    Quantidade
                  </th>
                  <th scope="col" className="px-4 py-2 text-right font-medium">
                    Preço médio
                  </th>
                  {showMarket && (
                    <th scope="col" className="px-4 py-2 text-right font-medium">
                      Cotação
                    </th>
                  )}
                  <th scope="col" className="px-4 py-2 text-right font-medium">
                    Custo total
                  </th>
                  {showMarket && (
                    <>
                      <th scope="col" className="px-4 py-2 text-right font-medium">
                        Valor de mercado
                      </th>
                      <th scope="col" className="px-4 py-2 text-right font-medium">
                        Resultado
                      </th>
                    </>
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
                {data.positions.map((position) => (
                  <tr key={position.ticker}>
                    <th scope="row" className="px-4 py-2 text-left font-medium">
                      {position.ticker}
                    </th>
                    <td className="px-4 py-2 text-right tabular-nums">
                      {formatQuantity(position.quantity, hidden)}
                    </td>
                    <td className="px-4 py-2 text-right tabular-nums">
                      {formatMoney(position.average_cost, position.currency, hidden)}
                    </td>
                    {showMarket && (
                      <td className="px-4 py-2 text-right tabular-nums">
                        {position.market_price === null ? (
                          <span className="text-zinc-500">indisponível</span>
                        ) : (
                          <>
                            {formatMoney(position.market_price, position.currency)}
                            {position.day_change_pct !== null && (
                              <span className="block text-xs">
                                <SignedPercent value={position.day_change_pct} label="hoje" />
                              </span>
                            )}
                          </>
                        )}
                      </td>
                    )}
                    <td className="px-4 py-2 text-right tabular-nums">
                      {formatMoney(position.total_cost, position.currency, hidden)}
                    </td>
                    {showMarket && (
                      <>
                        <td className="px-4 py-2 text-right tabular-nums">
                          {position.market_value === null
                            ? "—"
                            : formatMoney(position.market_value, position.currency, hidden)}
                        </td>
                        <td className="px-4 py-2 text-right">
                          {position.unrealized_profit === null ? (
                            "—"
                          ) : (
                            <>
                              <SignedMoney
                                amount={position.unrealized_profit}
                                currency={position.currency}
                                hidden={hidden}
                              />
                              {position.unrealized_pct !== null && (
                                <span className="block text-xs">
                                  <SignedPercent value={position.unrealized_pct} />
                                </span>
                              )}
                            </>
                          )}
                        </td>
                      </>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section aria-labelledby="vendas">
        <h2 id="vendas" className="text-lg font-semibold">
          Vendas realizadas ({data.realized.length})
        </h2>
        {data.realized.length === 0 ? (
          <p className="mt-2 text-sm text-zinc-600 dark:text-zinc-400">Nenhuma venda no arquivo.</p>
        ) : (
          <div className="mt-3 overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
            <table className="w-full min-w-[40rem] text-sm">
              <thead className="bg-zinc-50 text-left text-zinc-600 dark:bg-zinc-900 dark:text-zinc-400">
                <tr>
                  <th scope="col" className="px-4 py-2 font-medium">
                    Data
                  </th>
                  <th scope="col" className="px-4 py-2 font-medium">
                    Ativo
                  </th>
                  <th scope="col" className="px-4 py-2 text-right font-medium">
                    Quantidade
                  </th>
                  <th scope="col" className="px-4 py-2 text-right font-medium">
                    Valor líquido
                  </th>
                  <th scope="col" className="px-4 py-2 text-right font-medium">
                    Custo
                  </th>
                  <th scope="col" className="px-4 py-2 text-right font-medium">
                    Resultado
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
                {data.realized.map((sale, index) => (
                  <tr key={`${sale.trade_date}-${sale.ticker}-${index}`}>
                    <td className="px-4 py-2 tabular-nums">{formatDate(sale.trade_date)}</td>
                    <th scope="row" className="px-4 py-2 text-left font-medium">
                      {sale.ticker}
                    </th>
                    <td className="px-4 py-2 text-right tabular-nums">
                      {formatQuantity(sale.quantity, hidden)}
                    </td>
                    <td className="px-4 py-2 text-right tabular-nums">
                      {formatMoney(sale.proceeds, sale.currency, hidden)}
                    </td>
                    <td className="px-4 py-2 text-right tabular-nums">
                      {formatMoney(sale.cost_basis, sale.currency, hidden)}
                    </td>
                    <td className="px-4 py-2 text-right">
                      <SignedMoney amount={sale.profit} currency={sale.currency} hidden={hidden} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <p className="text-xs text-zinc-500">
        Preço médio inclui os custos informados. Resultado não realizado considera só a cotação, sem
        proventos. Valores de apoio: confira com um contador antes de declarar.
      </p>
    </div>
  );
}

function SummaryCard({
  item,
  hidden,
  showMarket,
}: {
  item: CurrencySummary;
  hidden: boolean;
  showMarket: boolean;
}) {
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-zinc-200 p-5 dark:border-zinc-800">
      <span className="text-xs font-semibold tracking-wide text-zinc-500 uppercase">
        {item.currency}
      </span>
      {showMarket && item.market_value !== null && (
        <div>
          <p className="text-sm text-zinc-600 dark:text-zinc-400">Valor de mercado</p>
          <p className="text-2xl font-semibold tabular-nums">
            {formatMoney(item.market_value, item.currency, hidden)}
          </p>
        </div>
      )}
      <div>
        <p className="text-sm text-zinc-600 dark:text-zinc-400">Custo da carteira</p>
        <p
          className={`${showMarket && item.market_value !== null ? "text-lg" : "text-2xl"} font-semibold tabular-nums`}
        >
          {formatMoney(item.total_cost, item.currency, hidden)}
        </p>
      </div>
      {showMarket && item.unrealized_profit !== null && (
        <div>
          <p className="text-sm text-zinc-600 dark:text-zinc-400">Resultado não realizado</p>
          <SignedMoney
            amount={item.unrealized_profit}
            currency={item.currency}
            hidden={hidden}
            className="text-lg"
          />
        </div>
      )}
      <div>
        <p className="text-sm text-zinc-600 dark:text-zinc-400">Lucro realizado nas vendas</p>
        <SignedMoney
          amount={item.realized_profit}
          currency={item.currency}
          hidden={hidden}
          className="text-lg"
        />
      </div>
      {showMarket && item.positions_without_quote > 0 && (
        <p className="text-xs text-amber-700 dark:text-amber-400">
          {item.positions_without_quote} ativo(s) sem cotação ficaram fora do valor de mercado.
        </p>
      )}
    </div>
  );
}

function SignedMoney({
  amount,
  currency,
  hidden,
  className = "",
}: {
  amount: string;
  currency: CurrencyCode;
  hidden: boolean;
  className?: string;
}) {
  const negative = isNegative(amount);
  const tone = hidden
    ? ""
    : negative
      ? "text-red-700 dark:text-red-400"
      : "text-emerald-700 dark:text-emerald-400";
  return (
    <span className={`font-semibold tabular-nums ${tone} ${className}`}>
      {!hidden && <span aria-hidden="true">{negative ? "▼ " : "▲ "}</span>}
      {formatMoney(amount, currency, hidden)}
      {!hidden && <span className="sr-only">{negative ? " (prejuízo)" : " (lucro)"}</span>}
    </span>
  );
}

function SignedPercent({ value, label }: { value: string; label?: string }) {
  const negative = isNegative(value);
  const tone = negative
    ? "text-red-700 dark:text-red-400"
    : "text-emerald-700 dark:text-emerald-400";
  return (
    <span className={`tabular-nums ${tone}`}>
      {formatPercent(value)}
      {label ? ` ${label}` : ""}
    </span>
  );
}
