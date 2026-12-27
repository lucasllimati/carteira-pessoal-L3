/** "Pendências": tudo o que espera uma resposta da pessoa, numa lista só. */
import type { EventSearch, PortfolioIssue } from "./api";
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

export type PendingSources = {
  issues: readonly PortfolioIssue[];
  events: EventSearch | null;
  overdue: readonly AgendaItem[];
  sources: readonly Freshness[];
  reminders: readonly Reminder[];
  newFiles: number;
};

function overdueItem(item: AgendaItem, hidden: boolean): PendingItem {
  const amount =
    item.amount === null
      ? ""
      : ` · ${formatMoney(item.amount, item.currency as CurrencyCode, hidden)}`;
  return {
    id: item.id,
    text: item.title,
    detail: `Venceu em ${formatDate(item.date)}${amount}`,
    href: item.kind === "darf" ? "/imposto" : "/agenda",
    action: "Resolver",
  };
}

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
      ],
    },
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
