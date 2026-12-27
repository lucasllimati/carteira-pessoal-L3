/** Conferir o saldo e fechar o mês: contas em texto decimal e frases da aba Saldo. */
import type { AccountClosing, BalanceCause, Closing } from "./api";
import { subtractMoney, sumMoney } from "./decimal";
import { formatDate, isNegative } from "./format";
import { parseDecimalInput } from "./forms";
import { count } from "./plural";

export type CheckState = "unchecked" | "stale" | "matches" | "differs";

/**
 * Como está a conferência de uma conta. `stale`: conferida num dia anterior ao que vale agora
 * (no mês em curso, ontem; no mês que acabou, antes do último dia).
 */
export function checkState(account: AccountClosing, asOf: string): CheckState {
  if (account.checked_on === null || account.difference === null) return "unchecked";
  if (account.difference !== "0.00") return "differs";
  return account.checked_on === asOf ? "matches" : "stale";
}

/** O saldo digitado, que pode ser negativo (cheque especial). `null` se não é um valor. */
export function parseBalance(text: string): string | null {
  const raw = text.trim().replace(/^[−–]/, "-");
  const negative = raw.startsWith("-");
  const value = parseDecimalInput(negative ? raw.slice(1) : raw, 2);
  if (value === null) return null;
  return negative && !/^0(\.0*)?$/.test(value) ? `-${value}` : value;
}

/** O que entrou, saiu e a diferença do período mostrado. */
export function monthMoves(account: AccountClosing): { came: string; went: string; net: string } {
  const came = sumMoney(account.days.map((d) => d.came_in));
  const went = sumMoney(account.days.map((d) => d.went_out));
  return { came, went, net: subtractMoney(came, went) };
}

/** O dia de menor saldo, para saber quando a conta ficou mais apertada; `null` sem dias. */
export function lowestDay(account: AccountClosing): { day: string; balance: string } | null {
  let lowest: { day: string; balance: string } | null = null;
  for (const { day, balance } of account.days) {
    if (lowest === null || isNegative(subtractMoney(balance, lowest.balance)))
      lowest = { day, balance };
  }
  return lowest;
}

/** A causa em palavras: o que o app achou e o que fazer. */
export function causeText(cause: BalanceCause): { title: string; hint: string } {
  switch (cause.kind) {
    case "duplicate":
      return {
        title: "Pode estar lançado duas vezes",
        hint: "Se for o mesmo dinheiro, exclua o que você lançou à mão.",
      };
    case "wrong_sign":
      return {
        title: "Entrada e saída podem estar trocadas",
        hint: "Edite o lançamento e troque o tipo.",
      };
    case "only_by_hand":
      return {
        title: "Lançado à mão, mas pode não ter passado no banco",
        hint: "Se não aconteceu, exclua. Se foi por outra conta, troque a conta.",
      };
    case "other_side":
      return {
        title: "Transferência que só aparece na outra conta",
        hint: "Importe o extrato desta conta ou lance o outro lado.",
      };
    case "gap":
      return {
        title: `Nenhum lançamento de ${formatDate(cause.start ?? "")} a ${formatDate(cause.end ?? "")}`,
        hint: "Se houve movimento, importe o extrato desses dias.",
      };
    case "opening":
      return {
        title: "O saldo inicial ainda não foi conferido",
        hint: "Veja se o valor e o dia são os do banco.",
      };
  }
}

/** O que falta para fechar, na ordem em que se resolve; vazio = pode fechar. */
export function missingToClose(data: Closing): string[] {
  const states = data.accounts.map((account) => checkState(account, data.as_of));
  const differs = states.filter((s) => s === "differs").length;
  const waiting = states.filter((s) => s === "unchecked" || s === "stale").length;
  return [
    ...(data.over ? [] : ["O mês ainda não acabou: dá para conferir agora e fechar depois."]),
    ...(waiting > 0 ? [`Falta conferir ${count(waiting, "conta", "contas")}.`] : []),
    ...(differs > 0
      ? [`${count(differs, "conta não bate", "contas não batem")} com o banco.`]
      : []),
  ];
}
