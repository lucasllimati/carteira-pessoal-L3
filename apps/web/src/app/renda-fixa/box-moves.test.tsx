import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { BoxMoves } from "@/lib/api";

import { BoxMovesList } from "./box-moves";

const found = {
  boxes: [
    { id: "a", name: "Viagem" },
    { id: "b", name: "Reserva" },
  ],
  moves: [
    {
      transaction: {
        id: "t",
        amount: "-200.00",
        currency: "BRL",
        posted_on: "2026-12-05",
        description: "Dinheiro guardado",
      },
      box_ids: ["a"],
      box_id: "a",
    },
  ],
} as unknown as BoxMoves;
const html = (data: BoxMoves, hidden = false) =>
  renderToStaticMarkup(<BoxMovesList found={data} hidden={hidden} onApply={async () => {}} />);

describe("movimentos do extrato para a caixinha", () => {
  it("diz o que foi e só oferece a caixinha que ainda não tem o movimento", () => {
    const text = html(found);
    expect(text).toMatch(/Guardou R\$\s200,00/);
    expect(text).toMatch(/selected=""[^>]*>Viagem|Viagem/);
    expect(text).not.toContain("Reserva");
  });

  it("some sem movimentos e respeita o modo oculto", () => {
    expect(html({ ...found, moves: [] })).toBe("");
    expect(html(found, true)).not.toContain("200,00");
  });
});
