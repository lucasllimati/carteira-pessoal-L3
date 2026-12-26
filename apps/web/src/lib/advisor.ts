/**
 * Resumo da carteira para o assessor (`/assessor` no Claude Code): um JSON montado no
 * navegador com os dados já carregados, em português e só com o que a análise usa.
 *
 * O download não passa pelo servidor, mas ao usar o arquivo no `/assessor` o conteúdo vai
 * para o modelo (Anthropic) e fica no histórico local do Claude Code. Por isso o padrão é
 * o resumo **sem valores** (percentuais, metas, preço teto e cotações públicas); o
 * completo (quantidades, preço médio, valores e notas) é escolha explícita da pessoa.
 * Sem valores, a distância ao preço médio e o resultado de cada ativo vão em faixas:
 * com a cotação, o número exato daria o preço médio.
 */
import { compareDecimal } from "./analysis";
import type { Portfolio, WatchItem } from "./api";
import { type Classed, classNameOf } from "./class-key";
import { CLASS_LABEL } from "./classes";
import type { CurrencyCode } from "./format";

export type AdvisorSummary = ReturnType<typeof advisorSummary>;

const BAND_EDGES = ["-50", "-30", "-20", "-10", "0", "10", "20", "30", "50"];

/** "23.40" → "20% a 30%"; abaixo de −50% e a partir de 50%, faixas abertas. */
export function percentBand(value: string | null): string | null {
  if (value === null) return null;
  const above = BAND_EDGES.filter((edge) => compareDecimal(value, edge) >= 0);
  const low = above.at(-1);
  if (low === undefined) return "abaixo de -50%";
  const high = BAND_EDGES[BAND_EDGES.indexOf(low) + 1];
  return high === undefined ? `${low}% ou mais` : `${low}% a ${high}%`;
}

export function advisorSummary(
  portfolio: Portfolio,
  watch: WatchItem[],
  currency: CurrencyCode,
  generatedAt: string,
  { withValues }: { withValues: boolean },
) {
  const summary = portfolio.summary.find((s) => s.currency === currency);
  const created = [
    ...new Set(
      [...(portfolio.custom_classes ?? []), ...portfolio.classes.map((c) => c.custom_class)].map(
        (c) => c?.id,
      ),
    ),
  ].filter((id) => id !== undefined);
  // O nome da classe criada é texto da pessoa: sem valores, sai só a classe-base e um número.
  const className = (of: Classed) =>
    withValues || !of.custom_class
      ? classNameOf(of)
      : `${CLASS_LABEL[of.asset_class]} (classe criada ${created.indexOf(of.custom_class.id) + 1})`;
  const owned = new Set(portfolio.positions.map((p) => p.ticker));
  return {
    gerado_em: generatedAt,
    moeda: currency,
    com_valores: withValues,
    cotacoes_ligadas: portfolio.quotes_requested,
    resumo: {
      // Sem cotação, o ativo entra pelo custo no valor atual e fica fora dos resultados.
      ativos_sem_cotacao: summary?.positions_without_quote ?? 0,
      resultado_com_proventos_pct: summary?.total_return_pct ?? null,
      ...(withValues && {
        aplicado: summary?.total_cost ?? null,
        valor_atual: summary?.current_value ?? null,
        resultado_cotacao: summary?.unrealized_profit ?? null,
        resultado_com_proventos: summary?.total_return ?? null,
        proventos_recebidos_todo_historico: summary?.income_received ?? null,
      }),
    },
    classes: portfolio.classes
      .filter((c) => c.currency === currency)
      .map((c) => ({
        classe: className(c),
        pct: c.weight_pct,
        meta: c.target_pct,
        ...(withValues && { valor: c.current_value, falta: c.target_gap }),
      })),
    posicoes: portfolio.positions
      .filter((p) => p.currency === currency)
      .map((p) => ({
        codigo: p.ticker,
        classe: className(p),
        pct_carteira: p.weight_pct,
        pct_classe: p.class_weight_pct,
        meta_na_classe: p.target_pct,
        cotacao: p.market_price,
        sem_cotacao: p.market_value === null,
        variacao_dia_pct: p.day_change_pct,
        preco_teto: p.ceiling_price,
        distancia_teto_pct: p.ceiling_gap_pct,
        custo_a_informar: p.cost_pending,
        ...(withValues
          ? {
              distancia_pm_pct: p.price_vs_average_pct,
              resultado_pct: p.unrealized_pct,
              resultado_com_proventos_pct: p.total_return_pct,
            }
          : {
              distancia_pm_faixa: percentBand(p.price_vs_average_pct),
              resultado_faixa: percentBand(p.unrealized_pct),
              resultado_com_proventos_faixa: percentBand(p.total_return_pct),
            }),
        ...(withValues && {
          quantidade: p.quantity,
          preco_medio: p.average_cost,
          aplicado: p.total_cost,
          valor_mercado: p.market_value,
          proventos_recebidos_todo_historico: p.income_received,
          falta_para_meta: p.target_gap,
        }),
      })),
    // Quem já está na carteira aparece em `posicoes`.
    acompanhamento: watch
      .filter((w) => w.currency === currency && !owned.has(w.ticker))
      .map((w) => ({
        codigo: w.ticker,
        teto: w.ceiling_price,
        cotacao: w.market_price,
        distancia_teto_pct: w.ceiling_gap_pct,
        ...(withValues && { nota: w.note }),
      })),
  };
}

/**
 * O conteúdo do arquivo: o resumo de uma moeda ou, em "Tudo", os das duas em `carteiras` (cada
 * uma com os seus pesos e metas, sem somar).
 */
export function advisorFile(
  portfolio: Portfolio,
  watch: WatchItem[],
  currency: CurrencyCode | null,
  generatedAt: string,
  options: { withValues: boolean },
) {
  const one = (each: CurrencyCode) => advisorSummary(portfolio, watch, each, generatedAt, options);
  return currency === null ? { carteiras: [one("BRL"), one("USD")] } : one(currency);
}

/** `resumo-carteira-AAAA-MM-DD.json` com a data local (não a UTC, que vira o dia às 21h). */
export function advisorFileName(at: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `resumo-carteira-${at.getFullYear()}-${pad(at.getMonth() + 1)}-${pad(at.getDate())}.json`;
}

/** Baixa o resumo como arquivo no computador da pessoa. */
export function downloadAdvisorSummary(summary: ReturnType<typeof advisorFile>, at: Date): void {
  const blob = new Blob([JSON.stringify(summary, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = advisorFileName(at);
  link.click();
  // Revogar na hora pode cancelar o download em alguns navegadores (Safari).
  window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
}
