/**
 * Máscara dos campos numéricos: o formulário guarda o texto simples ("1234,5", sem
 * pontos de milhar) e só a exibição ganha pontuação ("1.234,50"). Assim a leitura
 * (`parseDecimalInput`) continua igual e o caso ambíguo "2.500" não nasce da digitação.
 * Tudo em texto: nenhum valor passa por `number`.
 */
import { parseDecimalInput } from "./forms";

export type MaskOptions = {
  /** Casas decimais aceitas ao digitar. */
  decimals: number;
  /** Casas completadas com zero fora da edição (2 em dinheiro, 0 em quantidade e %). */
  fill: number;
  /** Aceita o sinal de menos na frente (dívida antiga do cartão). */
  negative?: boolean;
};

const PLAIN = /^-?\d*(?:,\d*)?$/;
const US_GROUPED = /^\d{1,3}(?:,\d{3})+\.\d+$/;
const BR_THOUSANDS = /^[1-9]\d{0,2}\.\d{3}$/;
const API_DECIMAL = /^-?\d+\.\d+$/;

/** "1234567,8" → "1.234.567,8". O que não é um número simples volta como veio. */
export function groupNumber(raw: string): string {
  if (!PLAIN.test(raw)) return raw;
  const sign = raw.startsWith("-") ? "-" : "";
  const [whole, fraction] = raw.slice(sign.length).split(",");
  const grouped = whole.replace(/\B(?=(\d{3})+$)/g, ".");
  return sign + grouped + (fraction === undefined ? "" : `,${fraction}`);
}

/** O texto fora da edição: com milhar e os centavos completos ("1500" → "1.500,00"). */
export function maskNumber(value: string, fill: number): string {
  const raw = value.trim();
  if (!PLAIN.test(raw) || !/\d/.test(raw)) return value;
  const sign = raw.startsWith("-") ? "-" : "";
  const [whole, fraction = ""] = raw.slice(sign.length).split(",");
  const decimals = fraction.padEnd(fill, "0");
  return groupNumber(`${sign}${whole || "0"}${decimals ? `,${decimals}` : ""}`);
}

/** Tira os pontos, a segunda vírgula, as casas a mais e o que não é número. */
function clean(text: string, { decimals, negative }: MaskOptions): string {
  const sign = negative && text.trim().startsWith("-") ? "-" : "";
  const chars = text.replace(/[^\d,]/g, "");
  const comma = chars.indexOf(",");
  if (comma === -1) return sign + chars.replace(/^0+(?=\d)/, "");
  const whole = chars.slice(0, comma).replace(/^0+(?=\d)/, "") || "0";
  if (decimals === 0) return sign + whole;
  return `${sign}${whole},${chars
    .slice(comma + 1)
    .replace(/,/g, "")
    .slice(0, decimals)}`;
}

/**
 * Valor colado ou preenchido de uma vez ("R$ 1.234,56", "1234.56", "1,234.56").
 * Em dinheiro (2 casas), "2.500" só pode ser milhar. Em preço ou quantidade ele é
 * ambíguo e volta como veio, para o formulário pedir a vírgula em vez de adivinhar.
 */
export function readPasted(text: string, options: MaskOptions): string {
  const value = text.replace(/[\s\u00a0]/g, "").replace(/^(-?)(?:R\$|US\$|\$)/i, "$1");
  const sign = value.startsWith("-") ? "-" : "";
  if (sign && !options.negative) return value;
  const digits = value.slice(sign.length);
  if (BR_THOUSANDS.test(digits)) {
    return options.decimals <= 2 ? sign + digits.replace(".", "") : digits;
  }
  const plain = US_GROUPED.test(digits) ? digits.replace(/,/g, "") : digits;
  const parsed = parseDecimalInput(plain, 20);
  return parsed === null ? value : sign + parsed.replace(".", ",");
}

/** Posição do cursor no texto pontuado, depois de `units` caracteres que contam. */
export function caretAfter(display: string, units: number): number {
  let seen = 0;
  for (let i = 0; i < display.length; i += 1) {
    if (seen === units) return i;
    if (display[i] !== ".") seen += 1;
  }
  return display.length;
}

/** O pedaço que entrou de `before` para `after` (o resto é prefixo e sufixo iguais). */
function inserted(before: string, after: string): string {
  const shortest = Math.min(before.length, after.length);
  let start = 0;
  while (start < shortest && before[start] === after[start]) start += 1;
  let end = 0;
  while (end < shortest - start && before.at(-1 - end) === after.at(-1 - end)) end += 1;
  return after.slice(start, after.length - end);
}

/**
 * Uma edição no campo: do texto que estava na tela para o novo. Uma tecla entra na
 * máscara (o ponto do teclado numérico vira vírgula); um texto inteiro é lido como colado.
 */
export function editNumber(
  before: string,
  after: string,
  caret: number,
  options: MaskOptions,
): { raw: string; caret: number } {
  const piece = inserted(before, after);
  if (piece.length > 1 && (/\D/.test(piece) || piece === after)) {
    const raw = readPasted(after, options);
    return { raw, caret: groupNumber(raw).length };
  }
  let text = after;
  if (piece === "." && after[caret - 1] === ".") {
    text = `${after.slice(0, caret - 1)},${after.slice(caret)}`;
  }
  // Uma segunda vírgula não muda o número: fica valendo a primeira escrita.
  if (piece === "," || piece === ".") {
    const others = text.slice(0, caret - 1) + text.slice(caret);
    if (others.includes(",")) text = others;
  }
  const raw = clean(text, options);
  // O mesmo tratamento no trecho antes do cursor diz quantos caracteres ficam à esquerda.
  const units = clean(text.slice(0, caret), options).length;
  return { raw, caret: caretAfter(groupNumber(raw), units) };
}

/** Valor da API ("1234.56") para o texto simples do campo ("1234,56"). */
export function fromApi(value: string): string {
  return API_DECIMAL.test(value) ? value.replace(".", ",") : value;
}
