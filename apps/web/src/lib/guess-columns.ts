/** As colunas de uma planilha pelo nome do cabeçalho: só adianta a escolha, a pessoa confere. */
import type { TableMapping } from "./api";

export type ColumnKey = Exclude<keyof TableMapping, "date_format" | "invert">;

// A ordem decide: cada coluna serve para uma coisa só, da mais específica para a mais geral.
const WORDS: [ColumnKey, RegExp][] = [
  ["subcategory", /sub ?-?categoria/],
  ["category", /categoria/],
  ["installments", /total.*parcela|n\S* de parcelas|qtd.*parcela|^parcelas$/],
  ["installment", /parcela(?!.*valor)/],
  ["title", /loja|plataforma|estabelecimento/],
  ["date", /^data|^dia$|^date$/],
  ["description", /descricao|historico|compra|lancamento|^item$|title|memo/],
  ["debit", /debito|saida/],
  ["credit", /credito|entrada/],
  ["amount", /valor|amount|preco|quantia/],
  ["identifier", /identificador|^id$/],
];

const plain = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();

export function guessColumns(headers: string[]): Partial<Record<ColumnKey, string>> {
  const found: Partial<Record<ColumnKey, string>> = {};
  const taken = new Set<string>();
  for (const [key, words] of WORDS) {
    // "Valor da compra" e "Data da compra" não são a descrição.
    const header = headers.find(
      (h) =>
        !taken.has(h) &&
        words.test(plain(h)) &&
        !(key === "description" && /^(valor|data)/.test(plain(h))) &&
        !(key === "installment" && /^valor/.test(plain(h))),
    );
    if (header === undefined) continue;
    found[key] = header;
    taken.add(header);
  }
  return found;
}
