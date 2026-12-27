/** O dinheiro dos próximos dias: o que resolveria a falta, em ordem do mais fácil. */
import type { CashAhead } from "./api";
import { subtractMoney } from "./decimal";

export type CashFix = { text: string; action?: string; tab?: "receivables" | "forecast" };

const covers = (have: string, need: string) => !subtractMoney(have, need).startsWith("-");

export function cashFixes(data: CashAhead, money: (value: string) => string): CashFix[] {
  if (data.short_on === null) return [];
  const fixes: CashFix[] = [];
  if (data.saved !== "0.00")
    fixes.push({
      text: covers(data.saved, data.missing)
        ? `Tirar ${money(data.missing)} da poupança, onde há ${money(data.saved)}.`
        : `A poupança tem ${money(data.saved)}: ajuda, mas não cobre tudo.`,
    });
  if (data.owed !== "0.00")
    fixes.push({
      text: covers(data.owed, data.missing)
        ? `Cobrar quem te deve: são ${money(data.owed)}, e isso cobre a falta.`
        : `Cobrar quem te deve: são ${money(data.owed)}, uma parte da falta.`,
      action: "Ver quem deve",
      tab: "receivables",
    });
  fixes.push({ text: "Mudar o dia de uma conta para depois de o dinheiro entrar." });
  return fixes;
}
