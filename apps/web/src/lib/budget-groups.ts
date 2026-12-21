import type { BudgetGroupInput, BudgetGroupLine } from "./api";
import { budgetText } from "./finance";
import { parseDecimalInput } from "./forms";

/** Mesmo teto do servidor (`MAX_NAME` e `MAX_GROUPS` dos grupos do orçamento). */
export const MAX_GROUP_NAME = 40;
export const MAX_GROUPS = 20;

export type GroupFormResult =
  { ok: true; input: BudgetGroupInput } | { ok: false; field: "name" | "percent"; message: string };

/**
 * Confere o formulário de grupo antes de enviar: nome de 1 a 40 caracteres e porcentagem
 * da receita acima de 0 e até 100, com até 2 casas. A conta fica no servidor; aqui só se
 * evita a ida e volta por um erro que dá para ver na hora.
 */
export function parseGroupForm(
  name: string,
  percent: string,
  categoryIds: Iterable<string>,
): GroupFormResult {
  const clean = name.trim().replace(/\s+/g, " ");
  if (clean === "") return { ok: false, field: "name", message: "Dê um nome ao grupo." };
  if (clean.length > MAX_GROUP_NAME) {
    return {
      ok: false,
      field: "name",
      message: `O nome pode ter até ${MAX_GROUP_NAME} caracteres.`,
    };
  }
  const value = parseDecimalInput(percent, 2);
  if (value === null || value.startsWith("-") || /^0(\.0+)?$/.test(value) || Number(value) > 100) {
    return {
      ok: false,
      field: "percent",
      message: "Informe a porcentagem da receita, acima de 0 e até 100 (ex.: 50 ou 12,5).",
    };
  }
  return {
    ok: true,
    input: { name: clean, percent: value, category_ids: [...new Set(categoryIds)] },
  };
}

/** "50.00" → "50"; "12.50" → "12,5": o campo abre como a pessoa escreveria. */
export function trimPercent(value: string): string {
  const trimmed = value.includes(".") ? value.replace(/\.?0+$/, "") : value;
  return trimmed.replace(".", ",") || "0";
}

/** A porcentagem do plano sem zeros à toa: "50.00" → "50%", "15.50" → "15,5%". */
export function percentLabel(value: string): string {
  return `${trimPercent(value)}%`;
}

/** O que dizer da soma das porcentagens: sobra para distribuir, fecha em 100 ou passa. */
export function allocationNote(allocated: string): { tone: "ok" | "warn"; text: string } {
  const sum = Number(allocated);
  if (sum > 100) {
    return {
      tone: "warn",
      text: `A soma dos grupos é ${percentLabel(allocated)} da receita: passa de 100%, então as metas não cabem juntas no mês.`,
    };
  }
  if (sum === 100) return { tone: "ok", text: "Os grupos usam toda a receita do mês." };
  return {
    tone: "ok",
    text: `Ainda dá para distribuir ${percentLabel((100 - sum).toFixed(2))} da receita.`,
  };
}

/** A situação do grupo em palavras; sem receita no mês não há meta para comparar. */
export function groupStatusText(line: Pick<BudgetGroupLine, "status" | "remaining" | "target">): {
  label: string;
  verb: "falta" | "passou" | null;
  amount: string | null;
} {
  if (line.target === null) {
    return { label: "Sem receita neste mês ainda", verb: null, amount: null };
  }
  return budgetText(line);
}

/** O grupo (outro que não o aberto) em que a categoria está hoje, para avisar que ela muda. */
export function otherGroupOf(
  groups: readonly Pick<BudgetGroupLine, "id" | "name" | "category_ids">[],
  categoryId: string,
  openId: string | null,
): string | null {
  return (
    groups.find((group) => group.id !== openId && group.category_ids.includes(categoryId))?.name ??
    null
  );
}
