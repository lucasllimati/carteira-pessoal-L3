import { describe, expect, it } from "vitest";

import { advisorFileName, advisorSummary, percentBand } from "./advisor";
import type { Portfolio, WatchItem } from "./api";

const portfolio = {
  quotes_requested: true,
  summary: [
    {
      currency: "BRL",
      total_cost: "1000.00",
      realized_profit: "0.00",
      market_value: "1200.00",
      unrealized_profit: "200.00",
      positions_without_quote: 0,
      current_value: "1200.00",
      holdings_value: "0.00",
      net_worth: "1200.00",
      income_received: "50.00",
      total_return: "250.00",
      total_return_pct: "25.00",
    },
  ],
  classes: [
    {
      currency: "BRL",
      asset_class: "acoes",
      current_value: "1200.00",
      total_cost: "1000.00",
      weight_pct: "100.00",
      target_pct: "60.00",
      positions: 1,
      target_gap: "-480.00",
    },
  ],
  positions: [
    {
      ticker: "ITSA4",
      name: "Nome do provedor",
      quantity: "100",
      average_cost: "10.00",
      total_cost: "1000.00",
      currency: "BRL",
      market_price: "12.00",
      market_value: "1200.00",
      unrealized_profit: "200.00",
      unrealized_pct: "20.00",
      day_change_pct: "0.50",
      price_vs_average_pct: "20.00",
      quote_as_of: null,
      weight_pct: "100.00",
      asset_class: "acoes",
      cost_pending: false,
      income_received: "50.00",
      total_return: "250.00",
      total_return_pct: "25.00",
      day_change: "5.97",
      ceiling_price: "15",
      ceiling_gap_pct: "20.00",
      bazin_ceiling: "8.33",
      recurring_per_share: null,
      months_held: null,
      class_weight_pct: "100.00",
      target_pct: "100.00",
      target_gap: "0.00",
    },
  ],
} as unknown as Portfolio;

const watch: WatchItem[] = [
  {
    ticker: "WEGE3",
    currency: "BRL",
    asset_class: "acoes",
    ceiling_price: "40",
    max_price_to_book: null,
    priority: null,
    note: "comprar em breve",
    market_price: "38.00",
    quote_as_of: null,
    day_change_pct: null,
    ceiling_gap_pct: "5.00",
  },
  {
    ticker: "SCHD",
    currency: "USD",
    asset_class: "acoes",
    ceiling_price: "30",
    max_price_to_book: null,
    priority: null,
    note: null,
    market_price: "28.00",
    quote_as_of: null,
    day_change_pct: null,
    ceiling_gap_pct: "6.00",
  },
];

const AT = "2026-11-19T12:00:00Z";

describe("advisorSummary", () => {
  it("sem valores: só percentuais, metas, preço teto e cotações públicas", () => {
    const summary = advisorSummary(portfolio, watch, "BRL", AT, { withValues: false });
    const text = JSON.stringify(summary);

    expect(summary).toMatchObject({
      gerado_em: AT,
      moeda: "BRL",
      com_valores: false,
      cotacoes_ligadas: true,
    });
    expect(summary.resumo).toEqual({
      ativos_sem_cotacao: 0,
      resultado_com_proventos_pct: "25.00",
    });
    expect(summary.classes).toEqual([{ classe: "Ações", pct: "100.00", meta: "60.00" }]);
    expect(summary.posicoes[0]).toMatchObject({
      codigo: "ITSA4",
      classe: "Ações",
      cotacao: "12.00",
      preco_teto: "15",
      distancia_teto_pct: "20.00",
      // Faixas, não o número: com a cotação, a distância exata daria o preço médio.
      distancia_pm_faixa: "20% a 30%",
      resultado_faixa: "20% a 30%",
      resultado_com_proventos_faixa: "20% a 30%",
      sem_cotacao: false,
    });
    expect(summary.acompanhamento).toEqual([
      { codigo: "WEGE3", teto: "40", cotacao: "38.00", distancia_teto_pct: "5.00" },
    ]);
    // Nada de quantidade, preço médio, valores em dinheiro ou notas.
    const keys = [...text.matchAll(/"([a-z_]+)":/g)].map((match) => match[1]);
    for (const key of [
      "quantidade",
      "preco_medio",
      "aplicado",
      "valor",
      "valor_atual",
      "valor_mercado",
      "falta",
      "falta_para_meta",
      "resultado_cotacao",
      "resultado_com_proventos",
      "proventos_recebidos_todo_historico",
      "nota",
    ]) {
      expect(keys).not.toContain(key);
    }
    // Nem o percentual exato de cada ativo (o agregado da carteira continua exato).
    for (const key of ["distancia_pm_pct", "resultado_pct", "resultado_com_proventos_pct"]) {
      expect(summary.posicoes[0]).not.toHaveProperty(key);
    }
  });

  it("completo: inclui valores, valor atual com custo dos sem cotação e notas", () => {
    const summary = advisorSummary(portfolio, watch, "BRL", AT, { withValues: true });

    expect(summary.com_valores).toBe(true);
    // Texto do provedor de cotações nunca vai para o resumo do assessor.
    expect(JSON.stringify(summary)).not.toContain("Nome do provedor");
    expect(summary.resumo).toEqual({
      ativos_sem_cotacao: 0,
      resultado_com_proventos_pct: "25.00",
      aplicado: "1000.00",
      valor_atual: "1200.00",
      resultado_cotacao: "200.00",
      resultado_com_proventos: "250.00",
      proventos_recebidos_todo_historico: "50.00",
    });
    expect(summary.classes[0]).toEqual({
      classe: "Ações",
      pct: "100.00",
      meta: "60.00",
      valor: "1200.00",
      falta: "-480.00",
    });
    expect(summary.posicoes[0]).toMatchObject({
      quantidade: "100",
      preco_medio: "10.00",
      aplicado: "1000.00",
      valor_mercado: "1200.00",
      proventos_recebidos_todo_historico: "50.00",
      falta_para_meta: "0.00",
      distancia_pm_pct: "20.00",
      resultado_pct: "20.00",
      resultado_com_proventos_pct: "25.00",
    });
    expect(summary.acompanhamento[0]).toMatchObject({ nota: "comprar em breve" });
  });
});

describe("percentBand", () => {
  it.each([
    ["-75.50", "abaixo de -50%"],
    ["-50.00", "-50% a -30%"],
    ["-0.01", "-10% a 0%"],
    ["0.00", "0% a 10%"],
    ["9.99", "0% a 10%"],
    ["49.99", "30% a 50%"],
    ["50.00", "50% ou mais"],
    [null, null],
  ])("%s → %s", (value, band) => {
    expect(percentBand(value)).toBe(band);
  });
});

describe("advisorFileName", () => {
  it("usa a data local, não a UTC", () => {
    expect(advisorFileName(new Date(2026, 10, 19, 23, 30))).toBe("resumo-carteira-2026-11-19.json");
  });
});

describe("classe criada pela pessoa", () => {
  const gold = { id: "c1", name: "Herança sintética" };
  const mine = {
    ...portfolio,
    custom_classes: [{ ...gold, currency: "BRL", base_class: "acoes" }],
    classes: portfolio.classes.map((c) => ({ ...c, custom_class: gold })),
    positions: portfolio.positions.map((p) => ({ ...p, custom_class: gold })),
  } as Portfolio;
  const build = (withValues: boolean) =>
    advisorSummary(mine, [], "BRL", "2026-12-25", { withValues });

  it("sem valores, o nome digitado não sai", () => {
    expect(build(false).classes[0].classe).toBe("Ações (classe criada 1)");
    expect(build(false).posicoes[0].classe).toBe("Ações (classe criada 1)");
    expect(JSON.stringify(build(false))).not.toContain(gold.name);
  });

  it("no completo, vai com o nome", () => {
    expect(build(true).classes[0].classe).toBe(gold.name);
  });
});
