/** Conciliar por renda: cada entrada do mês e os gastos presos a ela, em grupos (ADR 0052). */
import type { FinanceTransaction, Funding, FundingFlow } from "./api";
import { subtractMoney, sumMoney } from "./decimal";
import { entryOf } from "./entry-name";
import { type SourceUse, sourceUses } from "./funding";

export type PaidItem = {
  id: string;
  name: string;
  date: string;
  amount: string;
  /** A pessoa conferiu ou escolheu; senão, foi pela ordem das rendas. */
  chosen: boolean;
  /** O resto deste gasto saiu de outra renda. */
  part: boolean;
};
export type PaidGroup = { key: string; label: string; amount: string; items: PaidItem[] };
export type IncomeCard = Pick<
  SourceUse,
  "key" | "name" | "date" | "total" | "spent" | "stored" | "left"
> & {
  /** `earlier`: entrada do mês anterior; `had`: o que já estava na conta. */
  kind: "income" | "taken" | "earlier" | "had";
  /** A categoria da entrada: junta as parecidas (os rendimentos de cada fundo, por exemplo). */
  category: string | null;
  groups: PaidGroup[];
  /** Gastos e aplicações que ainda estão aqui só pela ordem: "Está certo" confirma estes. */
  open: string[];
  /** Tudo o que ela pagou foi conferido. */
  done: boolean;
};

export type Names = {
  /** Só os cartões de crédito: a compra aparece no cartão, não na categoria. */
  cards: ReadonlyMap<string, string>;
  categories: ReadonlyMap<string, string>;
};

const PLACE = { taken: 0, income: 1, earlier: 2, had: 3 };

const bigger = (a: { amount: string }, b: { amount: string }) => {
  const diff = subtractMoney(b.amount, a.amount);
  return diff === "0.00" ? 0 : diff.startsWith("-") ? -1 : 1;
};

function groupOf(flow: FundingFlow, target: FinanceTransaction, names: Names): [string, string] {
  if (flow.target === "left") return ["next", "Gastos do mês seguinte"];
  const category = flow.target_category_id
    ? (names.categories.get(flow.target_category_id) ?? "Categoria apagada")
    : "Sem categoria";
  if (flow.target === "stored")
    return [`stored:${flow.target_category_id}`, `Guardado: ${category}`];
  const card = names.cards.get(target.account_id);
  if (card !== undefined)
    return [`card:${target.account_id}`, /cart[ãa]o/i.test(card) ? card : `Cartão ${card}`];
  return [`category:${flow.target_category_id}`, category];
}

export function incomeCards(
  funding: Pick<Funding, "flows" | "transactions">,
  names: Names,
): IncomeCard[] {
  const byId = new Map(funding.transactions.map((t) => [t.id, t]));
  const sources = new Map<string, string[]>();
  for (const flow of funding.flows)
    if (flow.target_id)
      sources.set(flow.target_id, [
        ...(sources.get(flow.target_id) ?? []),
        flow.source_id ?? "before",
      ]);
  const cards = sourceUses(funding).map((use): IncomeCard => {
    const flows = funding.flows.filter((f) => (f.source_id ?? "before") === use.key);
    const { source, source_id } = flows[0];
    const kind =
      source === "before"
        ? source_id
          ? "earlier"
          : "had"
        : source === "taken"
          ? "taken"
          : "income";
    const groups = new Map<string, PaidGroup>();
    for (const flow of flows) {
      const target = flow.target_id ? byId.get(flow.target_id) : undefined;
      if (!target) continue;
      const [key, label] = groupOf(flow, target, names);
      const group = groups.get(key) ?? { key, label, amount: "0.00", items: [] };
      const same = group.items.find((item) => item.id === target.id);
      // Uma compra em várias categorias é uma linha só dentro do cartão.
      if (same) same.amount = sumMoney([same.amount, flow.amount]);
      else
        group.items.push({
          id: target.id,
          name: entryOf(target).name,
          date: target.posted_on,
          amount: flow.amount,
          chosen: flow.chosen,
          part: new Set(sources.get(target.id)).size > 1,
        });
      group.amount = sumMoney([group.amount, flow.amount]);
      groups.set(key, group);
    }
    const spending = flows.filter((f) => f.target_id);
    // Um gasto de duas rendas se confirma só na primeira: na outra, ele continua pela ordem.
    const open =
      kind === "income" || kind === "taken"
        ? [
            ...new Set(
              spending
                .filter((f) => !f.chosen && sources.get(f.target_id ?? "")?.[0] === use.key)
                .flatMap((f) => (f.target_id ? [f.target_id] : [])),
            ),
          ]
        : [];
    return {
      key: use.key,
      name: use.name,
      date: use.date,
      total: use.total,
      spent: use.spent,
      stored: use.stored,
      left: use.left,
      kind,
      category: flows[0].source_category_id,
      groups: [...groups.values()]
        .map((group) => ({ ...group, items: [...group.items].sort(bigger) }))
        .sort(bigger),
      open,
      done: open.length === 0 && spending.some((f) => f.chosen),
    };
  });
  // Lugar fixo: conferir ou trocar um gasto não muda os cartões de posição.
  return cards.sort(
    (a, b) =>
      PLACE[a.kind] - PLACE[b.kind] ||
      bigger({ amount: a.total }, { amount: b.total }) ||
      a.key.localeCompare(b.key),
  );
}

type Sums = Pick<IncomeCard, "total" | "spent" | "stored" | "left">;
export type IncomeGroup = Sums & { key: string; label: string; cards: IncomeCard[] };

export const totalsOf = (cards: Sums[]): Sums => ({
  total: sumMoney(cards.map((c) => c.total)),
  spent: sumMoney(cards.map((c) => c.spent)),
  stored: sumMoney(cards.map((c) => c.stored)),
  left: sumMoney(cards.map((c) => c.left)),
});

/** As entradas parecidas numa linha só: resgates juntos e as rendas pela categoria. */
export function incomeGroups(cards: IncomeCard[], categories: Names["categories"]): IncomeGroup[] {
  const groups = new Map<string, { label: string; cards: IncomeCard[] }>();
  for (const card of cards) {
    const [key, label] =
      card.kind === "taken"
        ? ["taken", "Resgates"]
        : card.kind === "earlier"
          ? ["earlier", "Entradas do mês anterior"]
          : card.kind === "had"
            ? ["had", card.name]
            : [
                `income:${card.category}`,
                (card.category && categories.get(card.category)) || "Entradas sem categoria",
              ];
    const group = groups.get(key) ?? { label, cards: [] };
    group.cards.push(card);
    groups.set(key, group);
  }
  return [...groups]
    .map(([key, group]) => ({ key, ...group, ...totalsOf(group.cards) }))
    .sort(
      (a, b) =>
        PLACE[a.cards[0].kind] - PLACE[b.cards[0].kind] ||
        bigger({ amount: a.total }, { amount: b.total }) ||
        a.key.localeCompare(b.key),
    );
}

export type Choice = {
  id: string;
  name: string;
  date: string;
  amount: string;
  /** Já escolhido para esta renda. */
  mine: boolean;
  /** De onde sai hoje. */
  from: string;
};

/** Os gastos e o que foi guardado, para pôr numa renda: do maior para o menor, com a origem de hoje. */
export function choicesFor(
  funding: Pick<Funding, "flows" | "transactions">,
  incomeId: string,
): Choice[] {
  const byId = new Map(funding.transactions.map((t) => [t.id, t]));
  const names = new Map(sourceUses(funding).map((use) => [use.key, use.name]));
  const found = new Map<string, FundingFlow[]>();
  for (const flow of funding.flows) {
    if (!flow.target_id) continue;
    if (flow.target === "left" && flow.source_id !== incomeId) continue; // do mês seguinte
    found.set(flow.target_id, [...(found.get(flow.target_id) ?? []), flow]);
  }
  return [...found]
    .flatMap(([id, flows]) => {
      const target = byId.get(id);
      if (!target) return [];
      return [
        {
          id,
          name: entryOf(target).name,
          date: target.posted_on,
          amount: sumMoney(flows.map((f) => f.amount)),
          mine: flows.some((f) => f.chosen && f.source_id === incomeId),
          from: [...new Set(flows.map((f) => names.get(f.source_id ?? "before") ?? ""))].join(
            " e ",
          ),
        },
      ];
    })
    .sort(bigger);
}
