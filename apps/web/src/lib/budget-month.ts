import { percentOf, subtractMoney, sumMoney } from "./decimal";

export type MonthBalance = {
  kind: "left" | "short";
  /** Sempre sem sinal: a palavra (sobrou ou faltou) diz o lado. */
  amount: string;
  /** Do que entrou, com uma casa; `null` quando não entrou nada no mês. */
  share: string | null;
};

/** O gasto do mês em reais: a soma do gasto de todas as categorias que gastaram. */
export function spentInMonth(lines: readonly { spent: string }[]): string {
  return sumMoney(lines.map((line) => line.spent));
}

/** O que sobrou (ou faltou) no mês: receita menos gasto, e quanto isso é da receita. */
export function monthBalance(income: string, spent: string): MonthBalance {
  const net = subtractMoney(income, spent);
  const short = net.startsWith("-");
  const amount = short ? net.slice(1) : net;
  return { kind: short ? "short" : "left", amount, share: percentOf(amount, income, 1) };
}
