/**
 * "À vista ou parcelado?": o dinheiro do preço à vista fica rendendo e paga as parcelas. O que
 * sobra (ou falta) no fim diz qual sai mais barato. Simulação: conta em `number`.
 */
import { toCents } from "./decimal";

export type InstallmentInput = {
  cash: string;
  /** Valor de cada parcela. */
  each: string;
  count: number;
  /** Rendimento por mês já sem imposto, "0.80" = 0,8%. */
  monthlyPct: string;
  /** Primeira parcela agora, na compra. */
  firstNow: boolean;
};
export type InstallmentResult = {
  /** Soma das parcelas. */
  total: string;
  /** Quanto custa hoje, em dinheiro de hoje, pagar as parcelas. */
  presentCost: string;
  /** À vista menos o custo de hoje das parcelas: positivo = parcelar sai mais barato. */
  difference: string;
  better: "cash" | "installments" | "same";
  /** Juros por mês embutidos nas parcelas, "2.35"; `null` sem juros. */
  hiddenPct: string | null;
};

const reais = (value: string) => Number(toCents(value)) / 100;

function presentValue(each: number, count: number, rate: number, firstNow: boolean): number {
  let total = 0;
  for (let i = 0; i < count; i += 1) total += each / (1 + rate) ** (firstNow ? i : i + 1);
  return total;
}

/** `null` com campo vazio, zerado ou fora da faixa. */
export function compareInstallments(input: InstallmentInput): InstallmentResult | null {
  const [cash, each, rate] = [reais(input.cash), reais(input.each), Number(input.monthlyPct) / 100];
  const { count, firstNow } = input;
  if (!(cash > 0) || !(each > 0) || !(rate >= 0) || !Number.isInteger(count)) return null;
  if (count < 1 || count > 120) return null;
  const cost = presentValue(each, count, rate, firstNow);
  const difference = Number((cash - cost).toFixed(2));
  return {
    total: (each * count).toFixed(2),
    presentCost: cost.toFixed(2),
    difference: difference.toFixed(2),
    better: difference > 0 ? "installments" : difference < 0 ? "cash" : "same",
    hiddenPct: hiddenRate(cash, each, count, firstNow),
  };
}

/** A taxa que iguala as parcelas ao preço à vista, por busca binária. */
function hiddenRate(cash: number, each: number, count: number, firstNow: boolean): string | null {
  if (each * count <= cash + 0.005) return null;
  let [low, high] = [0, 1];
  // Acima de 100% ao mês (ou com a primeira parcela já maior que o preço), não há taxa a dizer.
  if (presentValue(each, count, high, firstNow) > cash) return null;
  for (let i = 0; i < 60; i += 1) {
    const middle = (low + high) / 2;
    if (presentValue(each, count, middle, firstNow) > cash) low = middle;
    else high = middle;
  }
  return (high * 100).toFixed(2);
}
