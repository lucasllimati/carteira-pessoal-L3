import { describe, expect, it } from "vitest";

import type { RightsPosition } from "./api";
import { isOpen, rightsKindText, rightsMoveText, rightsOutcome, sortRights } from "./rights";

const right: RightsPosition = {
  ticker: "XPML12",
  kind: "right",
  main_ticker: "XPML11",
  quantity: "0",
  received: "3",
  exercised: "5",
  lapsed: "0",
  converted: "0",
  converted_on: null,
  bought: "3.00",
  sold: null,
  sold_without_price: false,
  moves: [{ day: "2026-02-01", kind: "received", quantity: "3", unit_price: null }],
};
const receipt: RightsPosition = { ...right, ticker: "XPML13", kind: "receipt", quantity: "5" };

describe("direitos e recibos", () => {
  it("nomeia o tipo e os movimentos", () => {
    expect(rightsKindText(right)).toBe("Direito de XPML11");
    expect(rightsKindText({ ...receipt, main_ticker: null })).toBe("Recibo");
    expect(rightsMoveText(right.moves[0]!)).toBe("Direito recebido");
  });

  it("resume o que aconteceu, sem quantidades com os valores ocultos", () => {
    expect(rightsOutcome(receipt)).toBe("Aguardando conversão");
    expect(rightsOutcome(right)).toBe("5 exercidos");
    expect(rightsOutcome({ ...right, exercised: "2.5", lapsed: "1", sold: "1.00" })).toBe(
      "2,5 exercidos, 1 não exercido, com venda registrada",
    );
    expect(rightsOutcome(right, true)).toBe("•• exercidos");
    expect(rightsOutcome({ ...right, exercised: "0" })).toBe("Encerrado");
  });

  it("põe os abertos primeiro", () => {
    expect(isOpen(receipt)).toBe(true);
    expect(sortRights([right, receipt]).map((p) => p.ticker)).toEqual(["XPML13", "XPML12"]);
  });
});
