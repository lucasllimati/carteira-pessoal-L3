/**
 * O gasto em horas de trabalho (ideia B8): quanto tempo de trabalho paga aquele valor, pela
 * receita média e pelas horas que a pessoa trabalha por mês. Desligado por padrão. Só as
 * horas ficam no navegador (por pessoa, `ownerTag`); a renda sai do resumo e não é guardada.
 */
import { toCents } from "./decimal";
import { ownerTag } from "./start-screen";

const KEY = "carteira:work-hours";
export const MAX_WORK_HOURS = 400;

/** Com o armazenamento bloqueado (navegação privada), a preferência só não é lembrada. */
function attempt<T>(action: () => T, fallback: T): T {
  try {
    return action();
  } catch {
    return fallback;
  }
}

/** Horas inteiras de 1 a 400; `null` para qualquer outra coisa. */
export function parseWorkHours(text: string): number | null {
  const value = /^\d{1,3}$/.test(text.trim()) ? Number(text) : 0;
  return value >= 1 && value <= MAX_WORK_HOURS ? value : null;
}

/** Horas por mês; `null` = desligado. */
export function workHours(email: string): number | null {
  return parseWorkHours(
    attempt(() => localStorage.getItem(`${KEY}:${ownerTag(email)}`), null) ?? "",
  );
}

export function saveWorkHours(email: string, hours: number | null): void {
  const key = `${KEY}:${ownerTag(email)}`;
  attempt(
    () =>
      hours === null ? localStorage.removeItem(key) : localStorage.setItem(key, String(hours)),
    undefined,
  );
}

const HOURS = new Intl.NumberFormat("pt-BR");

/** "45 min", "1 h 30 min", "27 h"; `null` sem gasto ou sem receita. */
export function workTime(amount: string, monthlyIncome: string, hours: number): string | null {
  const cost = toCents(amount);
  const income = toCents(monthlyIncome);
  if (cost <= BigInt(0) || income <= BigInt(0)) return null;
  const minutes = Math.round(Number(cost * BigInt(hours * 60)) / Number(income));
  if (minutes < 1) return "menos de 1 min";
  if (minutes < 60) return `${minutes} min`;
  if (minutes >= 600) return `${HOURS.format(Math.round(minutes / 60))} h`;
  const rest = minutes % 60;
  return `${Math.floor(minutes / 60)} h${rest === 0 ? "" : ` ${rest} min`}`;
}
