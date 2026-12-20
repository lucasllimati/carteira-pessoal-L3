/**
 * Códigos agrupados nos proventos (ADR 0029): direitos e recibos de subscrição contam com o
 * ativo principal (HGLG13 com HGLG11). O detalhe diz quanto veio de cada código.
 */

export type CodePart = { ticker: string; total: string };

/** "Inclui HGLG12 (R$ 1,00) e HGLG13 (R$ 8,40)"; vazio sem outro código no grupo. */
export function partsText(
  principal: string,
  parts: CodePart[] | undefined,
  money: (value: string) => string,
): string {
  const others = (parts ?? []).filter((part) => part.ticker !== principal);
  if (others.length === 0) return "";
  const items = others.map((part) => `${part.ticker} (${money(part.total)})`);
  const joined =
    items.length === 1 ? items[0] : `${items.slice(0, -1).join(", ")} e ${items.at(-1)}`;
  return `Inclui ${joined}`;
}

export type AssetGroup = {
  ticker: string;
  /** Igual a `ticker` = o código fica separado. */
  parent: string;
  automatic: boolean;
};

/** Texto de uma linha da lista de agrupamentos do Cadastro. */
export function groupText(group: AssetGroup): string {
  if (group.parent === group.ticker) return `${group.ticker} fica separado`;
  return `${group.ticker} conta com ${group.parent}${group.automatic ? " (automático)" : ""}`;
}
