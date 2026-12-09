import type { IncomeCheck, IncomeCheckItem } from "./api";

export const CHECK_STATUS_LABEL: Record<IncomeCheckItem["status"], string> = {
  missing: "Faltando",
  extra: "Sobrando",
  different: "Valor diferente",
};

/** Frase do resumo da conferência (sem valores: funciona com os valores ocultos). */
export function checkSummary(result: IncomeCheck): string {
  const count = result.items.length;
  const checked = result.checked.length;
  if (checked === 0 && result.failed.length === 0) {
    return "Nenhum ativo para conferir nesta carteira.";
  }
  const found =
    count === 0
      ? "Nenhuma diferença encontrada"
      : `${count} ${count === 1 ? "diferença para revisar" : "diferenças para revisar"}`;
  const assets = `${checked} ${checked === 1 ? "ativo conferido" : "ativos conferidos"}`;
  const failed =
    result.failed.length > 0
      ? ` O Yahoo não respondeu para ${result.failed.join(", ")}: tente de novo mais tarde.`
      : "";
  const skipped =
    result.skipped.length > 0
      ? ` Ficaram de fora (limite de ativos): ${result.skipped.length}.`
      : "";
  return `${found} (${assets}).${failed}${skipped}`;
}
