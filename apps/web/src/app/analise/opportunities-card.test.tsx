import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { opportunities } from "@/lib/analysis";
import type { Limits } from "@/lib/concentration";
import type { AssetPriceRanges, Position, PriceRanges, PriceWindow, WatchItem } from "@/lib/api";

import { DEFAULT_PERIOD } from "@/lib/price-range";

import { PeriodChart } from "./period-chart";
import { OpportunitiesCard, RangeBlock } from "./opportunities-card";
import { usePriceRanges } from "./use-price-ranges";

const mock = vi.hoisted(() => ({
  state: { kind: "loading" } as {
    kind: string;
    data?: unknown;
    message?: string;
    offline?: boolean;
  },
  /** De qual moeda e com ou sem cotações é a resposta guardada. */
  scope: "BRL true",
}));

vi.mock("@/components/use-resource", () => ({
  useResource: () => ({
    state: mock.state.data
      ? { ...mock.state, data: { scope: mock.scope, data: mock.state.data } }
      : mock.state,
    reload: async () => undefined,
  }),
}));

/** AAAA-MM-DD de `ago` dias atrás. */
const day = (ago: number) => new Date(Date.now() - ago * 86_400_000).toISOString().slice(0, 10);

function window(days: number, over: Partial<PriceWindow> = {}): PriceWindow {
  return {
    days,
    average: "12.00",
    low: "10.00",
    low_date: "2026-11-03",
    high: "14.00",
    high_date: "2026-12-01",
    sessions: 40,
    change_pct: null,
    unavailable: null,
    ...over,
  };
}

function ranges(over: Partial<PriceWindow> = {}): PriceRanges {
  return {
    currency: "BRL",
    quotes_requested: true,
    items: [
      {
        ticker: "ITSA4",
        windows: [
          window(30, { change_pct: "-3.10" }),
          window(60),
          window(90, { change_pct: "8.00", ...over }),
          window(120),
          window(180),
          window(365),
        ],
        points: [
          { date: day(1), close: "11.63" },
          { date: day(0), close: "12.00" },
        ],
      },
    ],
  };
}

function position(ticker: string, over: Partial<Position> = {}): Position {
  return {
    ticker,
    name: null,
    quantity: "10",
    average_cost: "9.50",
    total_cost: "95.00",
    currency: "BRL",
    market_price: "11.40",
    market_value: "114.00",
    price_vs_average_pct: "20.00",
    quote_as_of: null,
    asset_class: "acoes",
    ceiling_price: "13.00",
    ceiling_gap_pct: "12.31",
    ...over,
  } as Position;
}

const watch: WatchItem = {
  ticker: "WEGE3",
  currency: "BRL",
  asset_class: "acoes",
  ceiling_price: "45.00",
  max_price_to_book: null,
  priority: null,
  note: null,
  market_price: "40.00",
  quote_as_of: null,
  day_change_pct: null,
  ceiling_gap_pct: "11.11",
};

type CardProps = Omit<
  React.ComponentProps<typeof OpportunitiesCard>,
  "ranges" | "period" | "onPeriod"
>;

/** Como na aba: a busca fica fora do card. */
function Card(props: CardProps) {
  return (
    <OpportunitiesCard
      {...props}
      ranges={usePriceRanges(props.currency, props.quotes)}
      period={DEFAULT_PERIOD}
      onPeriod={() => undefined}
    />
  );
}

function render({
  hidden = false,
  quotes = true,
  items = [position("ITSA4")],
  limits = { asset: null, class: null } as Limits,
} = {}) {
  return renderToStaticMarkup(
    <Card
      positions={items}
      watch={[watch]}
      currency="BRL"
      hidden={hidden}
      quotes={quotes}
      limits={limits}
    />,
  );
}

beforeEach(() => {
  mock.scope = "BRL true";
  mock.state = { kind: "ready", data: ranges() };
});

describe("OpportunitiesCard: preço médio sem viés e limite por ativo", () => {
  it('a etiqueta do preço médio é neutra e fala em "o que você pagou"', () => {
    const html = render({
      items: [position("ITSA4", { market_price: "9", price_vs_average_pct: "-10.00" })],
    });

    expect(html).toContain("abaixo do que você pagou");
    // A etiqueta antiga ("abaixo do PM") não aparece mais como etiqueta.
    expect(html).not.toMatch(/whitespace-nowrap">abaixo do PM</);
    // Neutra (cinza), não a cor de "oportunidade".
    expect(html).toMatch(/bg-mist text-ink[^>]*>abaixo do que você pagou/);
  });

  it("explica que a barra do preço médio não diz se o preço está bom e que não é recomendação", () => {
    const html = render();

    expect(html).toContain("ela não diz se o preço está");
    expect(html).toContain("Não é recomendação de compra");
  });

  it("avisa o ativo que já passou do limite por ativo, e só ele", () => {
    const html = render({
      items: [position("BIG", { weight_pct: "30.00" }), position("SMALL", { weight_pct: "5.00" })],
      limits: { asset: "25", class: null },
    });

    expect(html.match(/Já passou do seu limite por ativo/g)).toHaveLength(1);
  });

  it("sem limite escolhido, nada é apontado", () => {
    const html = render({ items: [position("BIG", { weight_pct: "60.00" })] });

    expect(html).not.toContain("Já passou do seu limite por ativo");
  });
});

describe("OpportunitiesCard: lista compacta com situação", () => {
  it("uma linha fechada por ativo e a contagem de cada situação", () => {
    const html = render({
      items: [position("ITSA4"), position("PETR4", { ceiling_gap_pct: "-5" })],
    });

    expect(html.match(/<details class="group\/linha"/g)).toHaveLength(3);
    // ITSA4 e o acompanhado abaixo do teto; PETR4 acima; ninguém abaixo do que pagou.
    expect(html).toMatch(/Todos <span[^>]*>3</);
    expect(html).toMatch(/Abaixo do teto <span[^>]*>2</);
    expect(html).toMatch(/Acima do teto <span[^>]*>1</);
    expect(html).toMatch(/Abaixo do que paguei <span[^>]*>0</);
  });
});

describe("OpportunitiesCard: faixa de preço", () => {
  it("mostra o gráfico do período escolhido com a variação escrita, e nada sem fechamentos", () => {
    const html = render();
    expect(html).toMatch(/aria-label="ITSA4 em 90 dias: [^"]*8,00%"/);
    expect(html).not.toContain("em 30 dias");
    // O WEGE3, só acompanhado, não tem fechamentos nesta resposta. O ITSA4 aparece duas vezes:
    // na linha (computador) e no detalhe (celular), uma de cada vez na tela.
    expect(html.match(/<polyline/g)).toHaveLength(2);
    expect(html).toMatch(/hidden shrink-0 sm:block[\s\S]*sm:hidden/);
    expect(renderToStaticMarkup(<PeriodChart item={undefined} period={90} />)).toBe("");
  });

  it("mostra a frase do período, o PM e o teto, e a variação sobre a média", () => {
    const html = render();
    expect(html).toContain("Últimos 90 dias: média");
    expect(html).toMatch(/média\s*R\$\s*12,00, de\s*R\$\s*10,00 a\s*R\$\s*14,00/);
    expect(html).toMatch(/PM\s*R\$\s*9,50 · Teto\s*R\$\s*13,00/);
    // 11,40 contra média 12,00 = 5% abaixo.
    expect(html).toContain("Cotação de hoje 5,00% abaixo da média dos últimos 90 dias.");
  });

  it("o período começa em 90 dias e os seis botões existem", () => {
    const html = render();
    expect(html).toContain('aria-label="Período do gráfico, da média e da faixa de preço"');
    for (const name of ["30 dias", "60 dias", "120 dias", "6 meses", "12 meses"])
      expect(html).toContain(`>${name}</button>`);
    expect(html).toMatch(/aria-pressed="true"[^>]*>90 dias/);
    expect(html).toMatch(/aria-pressed="false"[^>]*>30 dias/);
  });

  it("explica a trilha uma vez, com formas e nomes (não só cor)", () => {
    const html = render({ items: [position("ITSA4"), position("PETR4")] });
    expect(html.match(/Como ler a trilha de preço/g)).toHaveLength(1);
    expect(html).toContain("mínima à máxima");
    expect(html).toContain("média do período");
    expect(html).toContain("cotação de hoje");
    expect(html).toContain("preço médio (PM)");
    expect(html).toContain("preço teto");
  });

  it("os períodos ficam num detalhe fechado, com data da mínima e da máxima", () => {
    const html = render();
    expect(html).toContain("Ver todos os períodos");
    expect(html).not.toMatch(/<details[^>]* open/);
    expect(html).toContain("03/11/2026");
    expect(html).toContain("01/12/2026");
    expect(html).toContain("40 pregões");
  });

  it("janela recusada diz o motivo no lugar da frase (e também no detalhe)", () => {
    mock.state = {
      kind: "ready",
      data: ranges({ unavailable: "possible_split", average: null, low: null, high: null }),
    };
    const html = render();
    expect(html).not.toContain("Últimos 90 dias: média");
    // Fora do detalhe (sempre renderizado): a mensagem está no lugar da frase.
    const outside = html.replace(/<details(?! class="group\/linha")[\s\S]*?<\/details>/g, "");
    expect(outside).toContain("possível desdobramento");
    expect(html).toContain("possível desdobramento");
  });

  it("o resumo do detalhe diz de qual ativo é (um por ativo na lista)", () => {
    const html = render({ items: [position("ITSA4"), position("PETR4")] });
    expect(html).toContain("Ver todos os períodos<span");
    expect(html).toContain("de ITSA4</span>");
  });

  it("não mostra a faixa de outra moeda enquanto a certa não chegou", () => {
    mock.scope = "USD true";
    mock.state = { kind: "ready", data: { ...ranges(), currency: "USD" } };
    const html = render();
    expect(html).toContain("Carregando a faixa de preço…");
    expect(html).not.toContain("Últimos 90 dias");
    expect(html).not.toContain("Sem fechamentos guardados");
  });

  it("não mostra a resposta de antes de as cotações serem ligadas", () => {
    mock.scope = "BRL false";
    mock.state = { kind: "ready", data: { ...ranges(), quotes_requested: false, items: [] } };
    const html = render();
    expect(html).toContain("Carregando a faixa de preço…");
    expect(html).not.toContain("Sem fechamentos guardados");
  });

  it("ativo sem nenhum fechamento guardado diz isso", () => {
    const html = render({ items: [position("PETR4")] });
    expect(html).toContain("Sem fechamentos guardados deste ativo.");
  });

  it("ocultar valores esconde os reais da faixa e do PM e do teto", () => {
    const html = render({ hidden: true });
    expect(html).not.toMatch(/R\$\s*\d/);
    expect(html).toContain("•••••");
    expect(html).toContain("abaixo da média dos últimos 90 dias");
  });

  it("carregando: a lista aparece e a faixa avisa que está chegando", () => {
    mock.state = { kind: "loading" };
    const html = render();
    expect(html).toContain("ITSA4");
    expect(html).toContain("Carregando a faixa de preço…");
    expect(html).not.toContain("Últimos 90 dias");
  });

  it("erro: a lista segue, com a mensagem e a nova tentativa", () => {
    mock.state = { kind: "error", message: "Servidor ocupado.", offline: false };
    const html = render();
    expect(html).toContain("ITSA4");
    expect(html).toContain("Não deu para carregar a faixa de preço. Servidor ocupado.");
    expect(html).toContain("Tentar de novo");
  });

  it("sem cotações ligadas, só o convite (sem períodos nem faixa)", () => {
    const html = render({ quotes: false });
    expect(html).toContain("Ligue as cotações para comparar com o preço de hoje.");
    expect(html).not.toContain("Período");
  });

  it("ativo só acompanhado mostra o teto e não o PM", () => {
    const html = render({ items: [] });
    expect(html).toContain("WEGE3");
    expect(html).toMatch(/Teto\s*R\$\s*45,00/);
    expect(html).not.toContain("PM ");
  });
});

describe("RangeBlock: o período escolhido manda", () => {
  const item: AssetPriceRanges = {
    ticker: "ITSA4",
    points: [],
    windows: [
      window(30, { average: "11.00", low: "10.50", high: "11.50" }),
      window(60, { average: "12.00", low: "10.40", high: "12.50" }),
      window(90, { average: "13.00", low: "10.30", high: "13.50" }),
      window(120, { average: "14.00", low: "10.20", high: "14.50" }),
    ],
  };
  const row = opportunities([position("ITSA4")], [])[0];

  function block(period: 30 | 60 | 90 | 120, over: Partial<AssetPriceRanges> = {}) {
    return renderToStaticMarkup(
      <RangeBlock
        row={row}
        period={period}
        status="ready"
        item={{ ...item, ...over }}
        hidden={false}
      />,
    );
  }

  it.each([
    [30, "11,00", "10,50", "11,50"],
    [60, "12,00", "10,40", "12,50"],
    [90, "13,00", "10,30", "13,50"],
    [120, "14,00", "10,20", "14,50"],
  ] as const)(
    "%i dias: a frase usa a média e os extremos desse período",
    (days, avg, low, high) => {
      const html = block(days);
      expect(html).toContain(`Últimos ${days} dias: média`);
      expect(html).toMatch(
        new RegExp(`média\\s*R\\$\\s*${avg}, de\\s*R\\$\\s*${low} a\\s*R\\$\\s*${high}`),
      );
      expect(html).toContain(`média dos últimos ${days} dias`);
    },
  );

  it("a variação é contra a média do período (11,40 contra 11,00 e contra 14,00)", () => {
    expect(block(30)).toContain("Cotação de hoje 3,64% acima da média dos últimos 30 dias.");
    expect(block(120)).toContain("Cotação de hoje 18,57% abaixo da média dos últimos 120 dias.");
  });

  it("janela recusada no período escolhido mostra o motivo fora do detalhe", () => {
    const refused = window(60, {
      unavailable: "short_history",
      average: null,
      low: null,
      high: null,
    });
    const html = block(60, {
      windows: [item.windows[0], refused, item.windows[2], item.windows[3]],
    });
    const outside = html.replace(/<details[\s\S]*?<\/details>/g, "");
    expect(outside).toContain("O histórico guardado é mais curto que 60 dias.");
    expect(outside).not.toContain("Últimos 60 dias");
  });
});
