/** "Pendências": tudo o que espera uma resposta da pessoa, numa lista só. */
import type { EventSearch, PortfolioIssue, RecurringOccurrence } from "./api";
import type { AgendaItem } from "./agenda";
import { type CurrencyCode, formatDate, formatMoney } from "./format";
import type { Freshness } from "./freshness";
import { groupByAsset, kindSummary } from "./issues";
import { count } from "./plural";
import type { Reminder } from "./reminders";

export type PendingItem = {
  id: string;
  text: string;
  detail?: string;
  href: string;
  action: string;
};
export type PendingGroup = { id: string; title: string; items: PendingItem[] };

/** Contas do mês cujo dia passou sem aparecer no extrato. */
export type MissingBill = Pick<
  RecurringOccurrence,
  "recurring_id" | "description" | "date" | "amount"
>;
/** O que o dia a dia espera: lançamentos a resolver, contas do mês e contas fixas achadas. */
export type FinancePending = {
  toResolve: number;
  due: number;
  found: number;
  /** Lançamentos com lembrete para hoje ou antes. */
  remind: number;
  missing: readonly MissingBill[];
};

export type PendingSources = {
  issues: readonly PortfolioIssue[];
  events: EventSearch | null;
  overdue: readonly AgendaItem[];
  sources: readonly Freshness[];
  reminders: readonly Reminder[];
  newFiles: number;
  /** Caixinhas sem saldo novo há mais de um mês. */
  staleBoxes: readonly { id: string; name: string; as_of: string | null }[];
  finance: FinancePending;
  /** O que passa do limite de concentração que a pessoa definiu ("ITSA4 com 32%"). */
  overLimit: readonly string[];
};

function overdueItem(item: AgendaItem, hidden: boolean): PendingItem {
  const amount =
    item.amount === null
      ? ""
      : ` · ${formatMoney(item.amount, item.currency as CurrencyCode, hidden)}`;
  if (item.kind === "maturity")
    return {
      id: item.id,
      text: `${item.title} já venceu`,
      detail: `Vencimento em ${formatDate(item.date)}${amount}. Se o dinheiro caiu na conta, registre o resgate.`,
      href: "/renda-fixa#venceu",
      action: "Registrar",
    };
  return {
    id: item.id,
    text: item.title,
    detail: `Venceu em ${formatDate(item.date)}${amount}`,
    href: item.kind === "darf" ? "/imposto" : "/agenda",
    action: "Resolver",
  };
}

function missingItem(bill: MissingBill): PendingItem {
  const income = !bill.amount.startsWith("-");
  return {
    id: `missing:${bill.recurring_id}:${bill.date.slice(0, 7)}`,
    text: `${bill.description} não apareceu no extrato`,
    detail: `Era para ${formatDate(bill.date)}. ${income ? "Se não vem mais" : "Se foi cancelada"}, pule o mês ou apague dos recorrentes.`,
    href: "/financas?aba=lancamentos",
    action: "Conferir",
  };
}

function financeItems({ toResolve, due, found, remind, missing }: FinancePending): PendingItem[] {
  const counted = [
    {
      id: "lembretes-de-lancamentos",
      n: remind,
      text: `${count(remind, "lançamento")} que você quis rever`,
      detail: "O dia que você marcou chegou.",
      href: "/financas?aba=lembretes",
      action: "Rever",
    },
    {
      id: "resolver",
      n: toResolve,
      text: `${count(toResolve, "lançamento")} do mês para resolver`,
      detail: "Sem isso, devolução e caixinha podem contar como renda ou gasto.",
      href: "/financas?aba=conciliar",
      action: "Resolver",
    },
    {
      id: "contas-do-mes",
      n: due,
      text: `${count(due, "conta")} do mês para confirmar`,
      detail: "O dia já chegou e o lançamento ainda não foi feito.",
      href: "/financas?aba=lancamentos",
      action: "Confirmar",
    },
    {
      id: "contas-fixas",
      n: found,
      text: `${count(found, "gasto")} que se repete${found === 1 ? "" : "m"} e ainda não ${found === 1 ? "é conta fixa" : "são contas fixas"}`,
      detail: "Cadastrados, entram na previsão e no quanto dá para gastar por dia.",
      href: "/financas?aba=previsao#gastos-que-voltam",
      action: "Cadastrar",
    },
  ]
    .filter((item) => item.n > 0)
    .map(({ id, text, detail, href, action }) => ({ id, text, detail, href, action }));
  return [...missing.map(missingItem), ...counted];
}

export const pendingCount = (groups: readonly PendingGroup[]) =>
  groups.reduce((sum, group) => sum + group.items.length, 0);

/** O que cabe no selo do menu. */
export const pendingBadge = (total: number) => (total > 99 ? "99+" : String(total));

/** Os grupos com algo a fazer, na ordem do que mais pesa. Vazio = nada pendente. */
export function pendingGroups(found: PendingSources, hidden: boolean): PendingGroup[] {
  const events = found.events;
  const toConfirm = events
    ? events.items.length + events.costs.filter((cost) => cost.unit_cost !== null).length
    : 0;
  const assets = groupByAsset(found.issues).map((asset) => ({
    id: `asset:${asset.ticker}`,
    text: asset.ticker,
    detail: asset.kinds.map(({ kind, count: n }) => kindSummary(kind, n)).join(", "),
    href: `/ativo?codigo=${encodeURIComponent(asset.ticker)}`,
    action: "Conferir",
  }));
  const groups: PendingGroup[] = [
    {
      id: "vencido",
      title: "Vencido",
      items: found.overdue.map((item) => overdueItem(item, hidden)),
    },
    {
      id: "carteira",
      title: "Investimentos",
      items: [
        ...(toConfirm > 0
          ? [
              {
                id: "events",
                text: `${count(toConfirm, "evento")} da B3 para confirmar`,
                href: "/lancamentos#eventos",
                action: "Confirmar",
              },
            ]
          : []),
        ...assets,
        ...(found.overLimit.length > 0
          ? [
              {
                id: "limites",
                text: `${count(found.overLimit.length, "item", "itens")} acima do seu limite de concentração`,
                detail: found.overLimit.join(", "),
                href: "/analise/risco",
                action: "Ver",
              },
            ]
          : []),
        ...found.staleBoxes.map((box) => ({
          id: `box:${box.id}`,
          text: `Atualizar o saldo de ${box.name}`,
          detail: box.as_of ? `Você informou o último em ${formatDate(box.as_of)}.` : undefined,
          href: "/renda-fixa#caixinhas",
          action: "Atualizar",
        })),
      ],
    },
    { id: "financas", title: "Finanças", items: financeItems(found.finance) },
    {
      id: "fontes",
      title: "Atualizar",
      items: [
        ...(found.newFiles > 0
          ? [
              {
                id: "folder",
                text: `${count(found.newFiles, "arquivo novo", "arquivos novos")} na sua pasta`,
                href: "/importar",
                action: "Ver",
              },
            ]
          : []),
        ...found.sources
          .filter((source) => source.ok === false)
          .map((source) => ({
            id: `source:${source.id}`,
            text: source.label,
            detail: source.detail,
            href: source.action?.href ?? "/em-dia",
            action: source.action?.label ?? "Ver",
          })),
      ],
    },
    {
      id: "lembretes",
      title: "Lembretes",
      items: found.reminders.map((item) => ({ ...item, action: "Abrir" })),
    },
  ];
  return groups.filter((group) => group.items.length > 0);
}
