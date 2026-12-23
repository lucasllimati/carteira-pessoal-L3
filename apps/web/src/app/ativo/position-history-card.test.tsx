import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { AssetHistoryRow } from "@/lib/api";

import { PositionHistoryCard } from "./position-history-card";

const mock = vi.hoisted(() => ({
  state: { kind: "loading" } as unknown,
  load: null as null | (() => Promise<unknown>),
  getAssetHistory: vi.fn(async (ticker: string) => [ticker]),
}));

vi.mock("@/components/use-resource", () => ({
  useResource: (load: () => Promise<unknown>) => {
    mock.load = load;
    return { state: mock.state, reload: async () => undefined };
  },
}));

vi.mock("@/lib/api", () => ({ getAssetHistory: mock.getAssetHistory }));

function row(overrides: Partial<AssetHistoryRow>): AssetHistoryRow {
  return {
    id: "r",
    day: "2026-01-10",
    kind: "buy",
    source: "manual",
    quantity: null,
    held: "0",
    currency: "BRL",
    unit_price: null,
    amount: null,
    fees: null,
    average: null,
    result: null,
    cost_pending: false,
    income_kind: null,
    held_on: null,
    note: null,
    ...overrides,
  };
}

/** Compra de 83 cotas, desdobramento 1:2 e venda de tudo: o caso do BBAS3. */
const SOLD_OUT: AssetHistoryRow[] = [
  row({ id: "1", day: "2025-03-10", kind: "buy", quantity: "83", held: "83" }),
  row({ id: "2", day: "2025-05-29", kind: "split", quantity: "83", held: "166" }),
  row({ id: "3", day: "2025-08-25", kind: "sell", quantity: "166", held: "0" }),
  row({ id: "4", day: "2025-08-26", kind: "income", held: "0", held_on: "2025-08-20" }),
];

function render(hidden = false) {
  return renderToStaticMarkup(<PositionHistoryCard ticker="BBAS3" hidden={hidden} version={0} />);
}

/** Só o texto, sem as marcas do HTML. */
const textOf = (html: string) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");

/** As células de uma linha da tabela "O que mudou" (a do mês pedido), na ordem das colunas. */
function rowCells(html: string, month: string): string[] {
  const table = html.slice(html.indexOf("O que mudou, mês a mês"));
  const line = table.split("<tr").find((part) => part.includes(month)) ?? "";
  return [...line.matchAll(/<t[dh][^>]*>(.*?)<\/t[dh]>/g)].map((cell) =>
    textOf(cell[1] ?? "").trim(),
  );
}

describe("PositionHistoryCard", () => {
  beforeEach(() => {
    mock.state = { kind: "loading" };
    // O período padrão conta até o mês atual: o relógio fica em janeiro de 2026.
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-01-15T12:00:00"));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("enquanto carrega, avisa e ainda mostra o título", () => {
    const html = render();
    expect(html).toContain("Quantidade ao longo do tempo");
    expect(html).toContain("Carregando a quantidade");
  });

  it("com erro, mostra a mensagem e o botão para tentar de novo", () => {
    mock.state = { kind: "error", message: "Servidor fora do ar.", offline: true };
    const html = render();
    expect(html).toContain("Servidor fora do ar.");
    expect(html).toContain("Tentar de novo");
  });

  it("sem compra, venda ou evento, explica em vez de desenhar um gráfico vazio", () => {
    mock.state = { kind: "ready", data: [row({ kind: "income", held: "5" })] };
    const html = render();
    expect(html).toContain("Nenhuma compra, venda ou evento deste ativo ainda");
    expect(html).not.toContain("<figure");
  });

  it("ativo vendido por inteiro: mostra o histórico, o máximo e o que mudou em cada mês", () => {
    mock.state = { kind: "ready", data: SOLD_OUT };
    const html = render();

    expect(html).toContain("Quantidade de BBAS3 ao fim de cada mês");
    expect(html).toContain("Quantidade hoje");
    expect(html).toContain("Maior quantidade");
    expect(html).toContain("em maio de 2025");
    expect(html).toContain("O que mudou, mês a mês");
    // Do mais novo ao mais antigo: agosto (vendeu 166) antes de maio (evento +83) e março.
    const changes = html.slice(html.indexOf("O que mudou, mês a mês"));
    const august = changes.indexOf("agosto de 2025");
    const may = changes.indexOf("maio de 2025");
    const march = changes.indexOf("março de 2025");
    expect(august).toBeGreaterThan(-1);
    expect(august).toBeLessThan(may);
    expect(may).toBeLessThan(march);
    // Cada coluna no seu lugar: mês, tinha, comprou, vendeu, eventos, ficou com.
    expect(rowCells(html, "agosto de 2025")).toEqual([
      "agosto de 2025",
      "166",
      "—",
      "166",
      "—",
      "0",
    ]);
    expect(rowCells(html, "maio de 2025")).toEqual(["maio de 2025", "83", "—", "—", "+83", "166"]);
    expect(rowCells(html, "março de 2025")).toEqual(["março de 2025", "0", "83", "—", "—", "83"]);
    // Mês parado (junho, julho) não entra na tabela de mudanças (só no gráfico).
    expect(changes).not.toContain("junho de 2025");
    expect(changes).not.toContain("julho de 2025");
  });

  it("abre no menor período que cobre tudo e deixa trocar", () => {
    mock.state = { kind: "ready", data: SOLD_OUT };
    const html = render();
    expect(html).toContain('aria-label="Período da quantidade"');
    expect(html).toMatch(/aria-pressed="true"[^>]*>12 meses/);
    expect(html).toContain("5 anos");
    expect(html).toContain("Tudo");
  });

  it("história longa abre em 5 anos", () => {
    mock.state = {
      kind: "ready",
      data: [row({ day: "2022-01-10", kind: "buy", quantity: "10", held: "10" })],
    };
    expect(render()).toMatch(/aria-pressed="true"[^>]*>5 anos/);
  });

  it("com os valores ocultos, não escreve nenhuma quantidade", () => {
    mock.state = { kind: "ready", data: SOLD_OUT };
    const html = render(true);

    expect(html).toContain("Gráfico escondido junto com os valores");
    expect(textOf(html)).not.toMatch(/\b(83|166)\b/);
    expect(html).toContain("•••••");
  });

  it("tabela longa mostra 12 meses e oferece mostrar mais", () => {
    const data = Array.from({ length: 15 }, (_, i) => {
      const month = String((i % 12) + 1).padStart(2, "0");
      const day = `${2024 + Math.floor(i / 12)}-${month}-05`;
      return row({ id: `b${i}`, day, kind: "buy", quantity: "1", held: String(i + 1) });
    });
    mock.state = { kind: "ready", data };

    expect(render()).toContain("Mostrar mais (3 restantes)");
  });

  it("comprou e vendeu tudo no mesmo mês: a maior quantidade é a do meio do mês, não zero", () => {
    mock.state = {
      kind: "ready",
      data: [
        row({ id: "1", day: "2026-01-05", kind: "buy", quantity: "100", held: "100" }),
        row({ id: "2", day: "2026-01-20", kind: "sell", quantity: "100", held: "0" }),
      ],
    };
    const text = textOf(render());

    expect(text).toMatch(/Maior quantidade 100 em janeiro de 2026/);
    expect(rowCells(render(), "janeiro de 2026")).toEqual([
      "janeiro de 2026",
      "0",
      "100",
      "100",
      "—",
      "0",
    ]);
  });

  it("quantidade fora do formato não derruba a página do ativo", () => {
    mock.state = { kind: "ready", data: [row({ kind: "buy", quantity: "1", held: "abc" })] };
    const html = render();

    expect(html).toContain("Não consegui montar a quantidade deste ativo");
    expect(html).not.toContain("<figure");
  });

  it("pede o histórico do ativo da página", async () => {
    render();
    await mock.load?.();

    expect(mock.getAssetHistory).toHaveBeenCalledWith("BBAS3");
  });
});
