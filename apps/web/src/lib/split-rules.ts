/** A divisão de sempre, em palavras. */
import type { FinanceAccount, SplitRule } from "./api";

export function ruleText(rule: SplitRule, accounts: Pick<FinanceAccount, "id" | "name">[]): string {
  const account = accounts.find((a) => a.id === rule.account_id)?.name;
  const where = [
    rule.pattern ? `"${rule.pattern}"` : "todas as compras",
    account && `em ${account}`,
  ]
    .filter(Boolean)
    .join(" ");
  const pct = rule.own_pct.replace(/\.?0+$/, "").replace(".", ",") || "0";
  return `${where}: ${pct === "0" ? "nada é seu" : `${pct}% é seu`}`;
}
