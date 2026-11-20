/**
 * Resumo da carteira para o assessor (`/assessor` no Claude Code): um JSON local, montado
 * no navegador com os dados já carregados, em português e só com o que a análise usa.
 * Tem valores reais: fica no computador da pessoa (o download nunca passa pelo servidor).
 */
import type { Portfolio, WatchItem } from "./api";
import { CLASS_LABEL } from "./classes";
import type { CurrencyCode } from "./format";

export type AdvisorSummary = ReturnType<typeof advisorSummary>;

export function advisorSummary(
  portfolio: Portfolio,
  watch: WatchItem[],
  currency: CurrencyCode,
  generatedAt: string,
) {
  const summary = portfolio.summary.find((s) => s.currency === currency);
  return {
    gerado_em: generatedAt,
    moeda: currency,
    resumo: {
      aplicado: summary?.total_cost ?? null,
      mercado: summary?.market_value ?? null,
      resultado_com_proventos: summary?.total_return ?? null,
      resultado_com_proventos_pct: summary?.total_return_pct ?? null,
      proventos_recebidos: summary?.income_received ?? null,
    },
    classes: portfolio.classes
      .filter((c) => c.currency === currency)
      .map((c) => ({
        classe: CLASS_LABEL[c.asset_class],
        valor: c.current_value,
        pct: c.weight_pct,
        meta: c.target_pct,
        falta: c.target_gap,
      })),
    posicoes: portfolio.positions
      .filter((p) => p.currency === currency)
      .map((p) => ({
        codigo: p.ticker,
        classe: CLASS_LABEL[p.asset_class],
        quantidade: p.quantity,
        preco_medio: p.average_cost,
        aplicado: p.total_cost,
        cotacao: p.market_price,
        valor_mercado: p.market_value,
        pct_carteira: p.weight_pct,
        pct_classe: p.class_weight_pct,
        meta_na_classe: p.target_pct,
        falta_para_meta: p.target_gap,
        resultado_pct: p.unrealized_pct,
        resultado_com_proventos_pct: p.total_return_pct,
        proventos_recebidos: p.income_received,
        preco_teto: p.ceiling_price,
        distancia_teto_pct: p.ceiling_gap_pct,
        distancia_pm_pct: p.price_vs_average_pct,
        custo_a_informar: p.cost_pending,
      })),
    acompanhamento: watch
      .filter((w) => w.currency === currency)
      .map((w) => ({
        codigo: w.ticker,
        teto: w.ceiling_price,
        cotacao: w.market_price,
        distancia_teto_pct: w.ceiling_gap_pct,
        nota: w.note,
      })),
  };
}

/** Baixa o resumo como arquivo local (`resumo-carteira-AAAA-MM-DD.json`). */
export function downloadAdvisorSummary(summary: AdvisorSummary): void {
  const blob = new Blob([JSON.stringify(summary, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `resumo-carteira-${summary.gerado_em.slice(0, 10)}.json`;
  link.click();
  URL.revokeObjectURL(url);
}
