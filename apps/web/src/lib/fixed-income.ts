/**
 * Indexador da renda fixa e título do Tesouro (ADR 0020): rótulos, leitura dos campos do
 * cadastro e o texto das estimativas. A projeção vem pronta da API; aqui não se calcula.
 */
import { parseDecimalInput } from "./forms";

export type IndexKind = "prefixed" | "cdi" | "ipca" | "selic";
export type TreasuryBond =
  | "selic"
  | "prefixado"
  | "prefixado_juros"
  | "ipca"
  | "ipca_juros"
  | "igpm_juros"
  | "renda_mais"
  | "educa_mais";

export type HoldingIndexer = { kind: IndexKind; rate: string };
export type HoldingTreasury = { bond: TreasuryBond; quantity: string };

/** Rótulo do bruto; o líquido estimado (com a tributação) vem à parte, com `NET_NOTE`. */
export const GROSS_ESTIMATE = "Estimativa bruta, antes do IR";
/** O mesmo, no meio de uma frase. */
export const GROSS_NOTE = "estimativa bruta, antes do IR";

/** Tributação do investimento, para o líquido estimado (caso rf-001). */
export type TaxRegime = "regressive" | "exempt" | "flat";

export const TAX_REGIME_LABEL: Record<TaxRegime, string> = {
  regressive: "CDB, RDB, LC ou debênture comum (tabela regressiva)",
  exempt: "LCI, LCA, CRI, CRA ou LIG emitido e aplicado até 31/12/2026 (isento)",
  flat: "LCI, LCA, CRI, CRA ou LIG pela lei nova (aplicações e renovações desde 2027 pagam 5%)",
};

/** Aviso do líquido: o que entra na conta e de onde vêm as regras. */
export const NET_NOTE =
  "Líquido estimado: IOF e IR que seriam retidos num resgate total na data, cada aplicação pelo seu prazo (tabela regressiva da Lei 11.033/2004; IOF do Decreto 6.306/2007; LCI, LCA, CRI, CRA e LIG pela Lei 15.588/2026: o aplicado até 31/12/2026 segue isento). Confira com um contador; regras podem mudar.";

export const INDEX_LABEL: Record<IndexKind, string> = {
  prefixed: "Prefixado (% ao ano)",
  cdi: "% do CDI",
  ipca: "IPCA + % ao ano",
  selic: "Selic + % ao ano",
};

export const TREASURY_LABEL: Record<TreasuryBond, string> = {
  selic: "Tesouro Selic",
  prefixado: "Tesouro Prefixado",
  prefixado_juros: "Tesouro Prefixado com Juros Semestrais",
  ipca: "Tesouro IPCA+",
  ipca_juros: "Tesouro IPCA+ com Juros Semestrais",
  igpm_juros: "Tesouro IGP-M com Juros Semestrais",
  renda_mais: "Tesouro Renda+ Aposentadoria Extra",
  educa_mais: "Tesouro Educa+",
};

// Mesmas faixas da API (mínimo, máximo, aceita o mínimo).
const RANGE: Record<IndexKind, [number, number, boolean]> = {
  prefixed: [0, 100, false],
  cdi: [0, 300, false],
  ipca: [0, 30, true],
  selic: [0, 10, true],
};

/** Exemplo de taxa no campo, por indexador. */
export const RATE_EXAMPLE: Record<IndexKind, string> = {
  prefixed: "12,5",
  cdi: "110",
  ipca: "6",
  selic: "0,116",
};

/** Indexador do formulário: `null` sem tipo escolhido, texto com o erro. */
export function parseIndexer(kind: IndexKind | "", rate: string): HoldingIndexer | null | string {
  if (kind === "") return null;
  const value = parseDecimalInput(rate, 4);
  if (value === null) return "Taxa do indexador inválida (até 4 casas decimais).";
  const [low, high, closed] = RANGE[kind];
  // Só a faixa usa número; o valor enviado é o texto.
  const number = Number(value);
  if (number > high || number < low || (number === low && !closed)) {
    return `Taxa do indexador: ${closed ? "de" : "acima de"} ${low} até ${high}.`;
  }
  return { kind, rate: value };
}

/** Título do Tesouro: exige vencimento, moeda em reais e quantidade em centésimos. */
export function parseTreasury(
  bond: TreasuryBond | "",
  quantity: string,
  maturity: string,
): HoldingTreasury | null | string {
  if (bond === "") return null;
  if (!maturity) return "Informe o vencimento do título do Tesouro.";
  const value = parseDecimalInput(quantity, 2);
  if (value === null || /^0(\.0*)?$/.test(value))
    return "Quantidade de títulos inválida (maior que zero, até 2 casas decimais).";
  return { bond, quantity: value };
}

/** "110% do CDI", "12% ao ano", "IPCA + 6% ao ano", "Selic + 0,116% ao ano". */
export function describeIndexer(indexer: HoldingIndexer): string {
  const rate = indexer.rate.replace(".", ",");
  if (indexer.kind === "cdi") return `${rate}% do CDI`;
  if (indexer.kind === "ipca") return `IPCA + ${rate}% ao ano`;
  if (indexer.kind === "selic") return `Selic + ${rate}% ao ano`;
  return `${rate}% ao ano`;
}
