import { describe, expect, it } from "vitest";

import { entryName } from "./entry-name";

const TAIL = " - •••.111.222-•• - BANCO EXEMPLO S.A. (0999) Agência: 1 Conta: 12345-6";

describe("entryName", () => {
  it.each([
    [`Transferência recebida pelo Pix - MARIA DA SILVA${TAIL}`, "Maria da Silva", "Pix recebido"],
    [
      `Transferência enviada pelo Pix - 12.345.678 JOSE BARBEIRO${TAIL}`,
      "Jose Barbeiro",
      "Pix enviado",
    ],
    [`Transferência Recebida - Mario Exemplo${TAIL}`, "Mario Exemplo", "Transferência recebida"],
    [`Transferência recebida pelo Pix - A7 DADOS E REDE${TAIL}`, "A7 Dados e Rede", "Pix recebido"],
    ["Transferência Recebida|MARIA DA SILVA", "Maria da Silva", "Transferência recebida"],
    ["Transferência enviada|JOSE EXEMPLO", "Jose Exemplo", "Transferência enviada"],
    ["Pagamento efetuado|LOJA EXEMPLO", "Loja Exemplo", "Pagamento"],
    ["Pagamento de boleto efetuado - BANCO XY S/A", "Banco XY S/A", "Boleto pago"],
  ])("encurta %s", (text, name, how) => {
    expect(entryName(text)).toEqual({ name, how });
  });

  it("não mexe no que já está bem escrito", () => {
    for (const text of ["Resgate RDB", "Pagamento de boleto efetuado - ", "12/2026"])
      expect(entryName(text)).toEqual({ name: text, how: null });
  });

  it("tira só as maiúsculas de um texto comum, sem estragar sigla", () => {
    expect(entryName("SUPERMERCADO DA VILA").name).toBe("Supermercado da Vila");
    expect(entryName("RESGATE RDB").name).toBe("Resgate RDB");
  });
});
