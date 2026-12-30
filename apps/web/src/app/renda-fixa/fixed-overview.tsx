"use client";

import { useState } from "react";

import { ColumnChart } from "@/components/charts/column-chart";
import { DonutChart, type DonutSlice } from "@/components/charts/donut-chart";
import { Segmented } from "@/components/segmented";
import { BTN_LINK, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import type { Holding } from "@/lib/api";
import { percentOf, sumMoney } from "@/lib/decimal";
import {
  FIXED_TYPES,
  type FixedGroup,
  fixedGroups,
  type FixedType,
  type GroupBy,
  nextGains,
  yieldRows,
} from "@/lib/fixed-overview";
import {
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  formatPercent,
  formatShare,
  toChartNumber,
} from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { count } from "@/lib/plural";

type View = "where" | "yield" | "next";
const SUBTITLES: Record<View, string> = {
  where: "Toque num grupo para ver os investimentos, e num investimento para abrir.",
  yield: "A taxa de cada um, da maior para a menor. Estimativa, antes do imposto.",
  next: "Quanto a taxa de cada um deve somar por mês, sem novos aportes e antes do imposto.",
};
// Escritas por extenso para o Tailwind achar; na ordem de `FIXED_TYPES`.
const BARS = [
  "bg-[var(--cat-1)]",
  "bg-[var(--cat-2)]",
  "bg-[var(--cat-3)]",
  "bg-[var(--cat-4)]",
  "bg-[var(--cat-5)]",
  "bg-[var(--cat-6)]",
  "bg-[var(--cat-7)]",
];
const MAX_SLICES = 7;

type Props = { holdings: Holding[]; hidden: boolean; onOpen: (holding: Holding) => void };

/** Caixinhas, CDB, Tesouro e o resto juntos: onde está, quanto rende e o que vem pela frente. */
export function FixedOverview({
  holdings,
  hidden,
  onOpen,
  start = "where",
}: Props & { start?: View }) {
  const [view, setView] = useState<View>(start);
  if (fixedGroups(holdings, "type", todayIso()).length === 0) return null;
  return (
    <section aria-labelledby="visao-renda-fixa" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="visao-renda-fixa" className={CARD_TITLE}>
            Tudo junto
          </h2>
          <p className={SUBTITLE}>{SUBTITLES[view]}</p>
        </div>
        <Segmented
          label="O que mostrar"
          value={view}
          onChange={setView}
          options={[
            { value: "where", label: "Onde está" },
            { value: "yield", label: "Quanto rende" },
            { value: "next", label: "Próximos 12 meses" },
          ]}
        />
      </div>
      {view === "where" && <Where holdings={holdings} hidden={hidden} onOpen={onOpen} />}
      {view === "yield" && <Yields holdings={holdings} hidden={hidden} onOpen={onOpen} />}
      {view === "next" && <Next holdings={holdings} hidden={hidden} />}
    </section>
  );
}

/** Cada divisão começa numa cor: trocar de "Banco" para "Prazo" muda a rosca mesmo com um grupo só. */
const FIRST_COLOR: Record<GroupBy, number> = { type: 0, bank: 1, index: 3, when: 5 };
const TOTAL_LABEL: Record<GroupBy, string> = {
  type: "Por tipo",
  bank: "Por banco",
  index: "Por indexador",
  when: "Por prazo",
};

const shifted = (index: number, first: number) =>
  index >= MAX_SLICES ? "var(--cat-other)" : `var(--cat-${((index + first) % MAX_SLICES) + 1})`;

/** Por tipo, a cor é sempre a do tipo; nas outras divisões, a da posição. */
function colorOf(by: GroupBy, group: FixedGroup, index: number): string {
  if (by !== "type") return shifted(index, FIRST_COLOR[by]);
  const at = FIXED_TYPES.indexOf(group.label as FixedType);
  return at < 0 || index >= MAX_SLICES ? "var(--cat-other)" : `var(--cat-${at + 1})`;
}

/** As fatias de um grupo aberto: os investimentos dele, com os menores juntos em "Outros". */
export function insideSlices(group: FixedGroup, money: (value: string) => string): DonutSlice[] {
  const slice = (key: string, label: string, value: string, index: number): DonutSlice => ({
    key,
    label,
    percent: Number(percentOf(value, group.total, 2) ?? "0"),
    text: money(value),
    color: shifted(index, 0),
  });
  const rest = group.items.slice(MAX_SLICES);
  return [
    ...group.items
      .slice(0, MAX_SLICES)
      .map((item, index) => slice(item.id, item.name, item.current_value, index)),
    ...(rest.length > 0
      ? [slice("outros", "Outros", sumMoney(rest.map((h) => h.current_value)), MAX_SLICES)]
      : []),
  ];
}

function Where({ holdings, hidden, onOpen }: Props) {
  const [by, setBy] = useState<GroupBy>("type");
  const [open, setOpen] = useState<string | null>(null);
  const [active, setActive] = useState<string | null>(null);
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const groups = fixedGroups(holdings, by, todayIso());
  const total = sumMoney(groups.map((g) => g.total));
  const inside = groups.find((g) => g.key === open);
  // Aberto um grupo, a rosca mostra os investimentos dele, como a lista ao lado.
  const slices = inside
    ? insideSlices(inside, money)
    : groups.map((group, index) => ({
        key: group.key,
        label: group.label,
        percent: group.percent,
        text: money(group.total),
        color: colorOf(by, group, index),
      }));
  const go = (key: string | null) => {
    setActive(null);
    setOpen(key);
  };
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Segmented
          label="Separar por"
          value={by}
          onChange={(next) => {
            go(null);
            setBy(next);
          }}
          options={[
            { value: "type", label: "Tipo" },
            { value: "bank", label: "Banco" },
            { value: "index", label: "Indexador" },
            { value: "when", label: "Prazo" },
          ]}
        />
        {inside && (
          <button type="button" onClick={() => go(null)} className={BTN_LINK}>
            ← Todos
          </button>
        )}
      </div>
      <div className="grid items-center gap-6 md:grid-cols-[14rem_minmax(0,1fr)]">
        {!hidden && (
          <DonutChart
            slices={slices}
            totalLabel={inside?.label ?? TOTAL_LABEL[by]}
            totalText={formatCompactMoney(toChartNumber(inside?.total ?? total), "BRL", hidden)}
            active={active}
            onActive={setActive}
            onChoose={(key) => {
              if (!inside) return go(key);
              const holding = inside.items.find((item) => item.id === key);
              if (holding) onOpen(holding);
            }}
            ariaLabel={slices
              .map((s) => `${s.label} ${s.percent.toLocaleString("pt-BR")}%`)
              .join(", ")}
          />
        )}
        <div className={hidden ? "md:col-span-2" : ""}>
          <p aria-live="polite" className="pb-2 font-semibold">
            {inside ? `${inside.label}: ${money(inside.total)}` : `Total: ${money(total)}`}
          </p>
          <ul className="divide-line divide-y text-sm">
            {inside
              ? inside.items.map((holding, index) => (
                  <Row
                    key={holding.id}
                    label={holding.name}
                    note={[holding.institution, holding.rate_label].filter(Boolean).join(" · ")}
                    value={money(holding.current_value)}
                    color={hidden ? undefined : shifted(index, 0)}
                    onHover={(on) =>
                      setActive(on ? (index < MAX_SLICES ? holding.id : "outros") : null)
                    }
                    onPress={() => onOpen(holding)}
                  />
                ))
              : groups.map((group, index) => (
                  <Row
                    key={group.key}
                    label={group.label}
                    note={count(group.items.length, "investimento")}
                    value={
                      hidden
                        ? money(group.total)
                        : `${money(group.total)} · ${formatShare(group.percent.toFixed(2))}`
                    }
                    color={hidden ? undefined : colorOf(by, group, index)}
                    onHover={(on) => setActive(on ? group.key : null)}
                    onPress={() => go(group.key)}
                  />
                ))}
          </ul>
        </div>
      </div>
    </>
  );
}

function Row({
  label,
  note,
  value,
  color,
  onPress,
  onHover,
}: {
  label: string;
  note: string;
  value: string;
  color?: string;
  onPress: () => void;
  onHover?: (on: boolean) => void;
}) {
  return (
    <li onMouseEnter={() => onHover?.(true)} onMouseLeave={() => onHover?.(false)}>
      <button
        type="button"
        onClick={onPress}
        onFocus={() => onHover?.(true)}
        onBlur={() => onHover?.(false)}
        className="focus-visible:outline-brand hover:bg-mist flex min-h-12 w-full items-center gap-3 rounded px-1 py-1.5 text-left focus-visible:outline-2"
      >
        {color && (
          <span
            aria-hidden="true"
            className="size-2.5 shrink-0 rounded-sm"
            style={{ background: color }}
          />
        )}
        <span className="min-w-0 flex-1">
          <span className="block font-medium break-words">{label}</span>
          {note && <span className="text-muted block text-xs break-words">{note}</span>}
        </span>
        <span className="shrink-0 text-right tabular-nums">{value}</span>
        <span aria-hidden="true" className="text-muted">
          ›
        </span>
      </button>
    </li>
  );
}

function Yields({ holdings, hidden, onOpen }: Props) {
  const { rows, missing } = yieldRows(holdings);
  const top = Math.max(1, ...rows.map((row) => toChartNumber(row.annual)));
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <>
      {rows.length > 0 && (
        <>
          <p className="font-semibold">
            Juntos, cerca de {money(sumMoney(rows.map((row) => row.month)))} por mês
          </p>
          <ul className="flex flex-col gap-1">
            {rows.map(({ holding, annual, month }) => (
              <li key={holding.id}>
                <button
                  type="button"
                  onClick={() => onOpen(holding)}
                  className="focus-visible:outline-brand hover:bg-mist flex w-full flex-col gap-1.5 rounded-lg px-1 py-2 text-left text-sm focus-visible:outline-2"
                >
                  <span className="flex w-full flex-wrap justify-between gap-x-3">
                    <span className="min-w-0 font-medium break-words">
                      {holding.name}
                      {holding.institution && (
                        <span className="text-muted font-normal"> · {holding.institution}</span>
                      )}
                    </span>
                    <span className="tabular-nums">
                      {formatPercent(annual).replace("+", "")} ao ano
                      <span className="text-muted"> · cerca de {money(month)} por mês</span>
                    </span>
                  </span>
                  <span
                    aria-hidden="true"
                    className="bg-mist block h-2 w-full overflow-hidden rounded-full"
                  >
                    <span
                      className="bg-series-1 block h-full rounded-full"
                      style={{ width: `${(toChartNumber(annual) / top) * 100}%` }}
                    />
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      <NoRate missing={missing} onOpen={onOpen} />
    </>
  );
}

function NoRate({ missing, onOpen }: { missing: Holding[]; onOpen: Props["onOpen"] }) {
  if (missing.length === 0) return null;
  return (
    <div className="text-sm">
      <p className="text-muted">
        Sem taxa no cadastro, então fora desta conta. Toque para abrir e informar em Editar:
      </p>
      <ul className="flex flex-wrap gap-x-4">
        {missing.map((holding) => (
          <li key={holding.id}>
            <button type="button" onClick={() => onOpen(holding)} className={BTN_LINK}>
              {holding.name}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Next({ holdings, hidden }: Omit<Props, "onOpen">) {
  const { types, months, total } = nextGains(holdings, todayIso());
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  if (types.length === 0)
    return (
      <p className="text-muted text-sm">
        Aparece quando ao menos um investimento tem a taxa no cadastro (Editar, em Projeção).
      </p>
    );
  const left = yieldRows(holdings).missing.length;
  return (
    <>
      <p className="font-semibold">Cerca de {money(total)} em 12 meses</p>
      <ColumnChart
        ariaLabel="Rendimento estimado por mês nos próximos 12 meses, por tipo, em reais"
        stacked
        hidden={hidden}
        heightClass="h-64"
        series={types.map((type) => ({ name: type, colorClass: BARS[FIXED_TYPES.indexOf(type)] }))}
        extraNames={["Total do mês"]}
        footer={{ total: [...types.map((_, i) => i), types.length] }}
        formatTick={(value) => formatCompactMoney(value, "BRL", hidden)}
        maxLabels={12}
        columns={months.map((m) => ({
          key: m.month,
          label: formatMonth(m.month),
          title: formatMonthLong(m.month),
          values: m.parts.map(toChartNumber),
          texts: m.parts.map(money),
          extras: [money(m.total)],
        }))}
      />
      <p className="text-muted text-xs">
        Pela taxa de cada um e pela média recente do CDI, da Selic e do IPCA. O que vence para de
        contar no mês do vencimento.
        {left > 0 && ` Fora da conta, sem taxa: ${count(left, "investimento")}.`}
      </p>
    </>
  );
}
