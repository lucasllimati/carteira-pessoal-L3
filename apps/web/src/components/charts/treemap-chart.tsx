"use client";

import { useMemo, useState } from "react";

import { squarify } from "@/lib/treemap";

import { ChartHead, DAY_MAP_HELP, TREEMAP_HELP } from "./chart-help";
import { CHART_FIGURE, ChartTip, ChartTipStrip, type Tip } from "./chart-tip";

/**
 * Concentração em blocos (skill dataviz: parte do todo com muitas partes). Dois níveis:
 * grupos (classes) e, dentro, os itens (ativos), com área proporcional ao valor. A cor
 * segue o grupo (de quem chama, em ordem fixa); o bloco é um tom claro da cor e o texto
 * fica na cor de texto, com 2px de espaço entre blocos. O desenho tem proporção fixa
 * (100:55), então os blocos ficam quadrados em qualquer largura. Rótulo só onde cabe;
 * dica no hover; todos os itens numa tabela que se abre (teclado e leitor de tela).
 * Números prontos para desenhar; textos já formatados vêm de quem chama.
 */
export type TreemapGroup = {
  key: string;
  label: string;
  color: string;
  items: {
    key: string;
    label: string;
    value: number;
    valueText: string;
    shareText: string;
    /** A variação do dia: pinta o bloco no lugar da cor do grupo e vem embaixo do nome. */
    day?: { text: string; color: string };
  }[];
};

const HEIGHT = 55; // altura do desenho para largura 100
const LABEL_MIN_W = 12; // % da largura para caber o rótulo
const LABEL_MIN_H = 22; // % da altura para caber duas linhas

const pct = (value: number) => `${value}%`;

export function TreemapChart({ groups, ariaLabel }: { groups: TreemapGroup[]; ariaLabel: string }) {
  const [active, setActive] = useState<string | null>(null);

  const tiles = useMemo(() => {
    const outer = squarify(
      groups.map((g) => ({ key: g.key, value: g.items.reduce((s, i) => s + i.value, 0) })),
      { x: 0, y: 0, w: 100, h: HEIGHT },
    );
    return outer.flatMap((rect) => {
      const group = groups.find((g) => g.key === rect.key)!;
      return squarify(
        group.items.map((i) => ({ key: i.key, value: i.value })),
        rect,
      ).map((inner) => ({
        id: `${group.key}:${inner.key}`,
        left: inner.x,
        top: (inner.y / HEIGHT) * 100,
        width: inner.w,
        height: (inner.h / HEIGHT) * 100,
        group,
        item: group.items.find((i) => i.key === inner.key)!,
      }));
    });
  }, [groups]);

  if (tiles.length === 0) return null;
  const current = tiles.find((t) => t.id === active);
  const byDay = tiles.some((t) => t.item.day);
  const largest = tiles.reduce((a, b) => (b.item.value > a.item.value ? b : a));
  const tipOf = ({ item, group }: (typeof tiles)[number]): Tip => ({
    title: group.label,
    rows: [
      { name: item.label, value: item.valueText, color: group.color },
      { name: "Da carteira", value: item.shareText },
      ...(item.day ? [{ name: "Hoje", value: item.day.text }] : []),
    ],
  });

  return (
    <figure aria-label={ariaLabel} className={CHART_FIGURE}>
      <ChartHead lines={byDay ? DAY_MAP_HELP : TREEMAP_HELP}>
        {!byDay && (
          <ul className="text-muted flex flex-wrap gap-x-4 gap-y-1 text-xs" aria-hidden="true">
            {groups.map((g) => (
              <li key={g.key} className="flex items-center gap-2">
                <span className="size-2.5 rounded-sm" style={{ background: g.color }} />
                {g.label}
              </li>
            ))}
          </ul>
        )}
      </ChartHead>
      <div
        aria-hidden="true"
        className="relative aspect-[20/11] w-full"
        onPointerLeave={() => setActive(null)}
      >
        {tiles.map((t) => {
          const big = t.width >= LABEL_MIN_W && t.height >= LABEL_MIN_H;
          return (
            <div
              key={t.id}
              onPointerEnter={() => setActive(t.id)}
              onPointerDown={() => setActive(t.id)}
              className={`absolute overflow-hidden rounded-[4px] text-xs ${big ? "p-1.5" : ""}`}
              style={{
                // 1px de cada lado: 2px de espaço entre blocos vizinhos, sem borda.
                left: `calc(${pct(t.left)} + 1px)`,
                top: `calc(${pct(t.top)} + 1px)`,
                width: `max(0px, calc(${pct(t.width)} - 2px))`,
                height: `max(0px, calc(${pct(t.height)} - 2px))`,
                background:
                  t.item.day?.color ??
                  `color-mix(in oklab, ${t.group.color} ${active === t.id ? 45 : 30}%, var(--surface))`,
              }}
            >
              {big && (
                <>
                  <span className="text-ink block truncate font-semibold">{t.item.label}</span>
                  <span className="text-ink block truncate tabular-nums">
                    {t.item.day?.text ?? t.item.shareText}
                  </span>
                </>
              )}
            </div>
          );
        })}
        {current && (
          <ChartTip
            tip={tipOf(current)}
            x={current.left + current.width / 2}
            gap={current.width / 2}
            top={Math.min(current.top, 70)}
          />
        )}
      </div>
      <ChartTipStrip tip={tipOf(current ?? largest)} />
      <details className="text-sm">
        <summary className="text-brand focus-visible:outline-brand cursor-pointer font-medium focus-visible:outline-2">
          Ver todos os ativos em tabela
        </summary>
        <table className="mt-2 w-full text-sm">
          <caption className="sr-only">{ariaLabel}</caption>
          <thead className="text-muted text-xs">
            <tr>
              <th scope="col" className="py-1.5 text-left font-medium">
                Ativo
              </th>
              <th scope="col" className="py-1.5 text-left font-medium">
                Classe
              </th>
              <th scope="col" className="py-1.5 text-right font-medium">
                Valor
              </th>
              <th scope="col" className="py-1.5 text-right font-medium">
                % da carteira
              </th>
              {byDay && (
                <th scope="col" className="py-1.5 text-right font-medium">
                  Hoje
                </th>
              )}
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {groups.flatMap((g) =>
              g.items.map((i) => (
                <tr key={`${g.key}:${i.key}`}>
                  <th scope="row" className="py-1.5 text-left font-semibold">
                    {i.label}
                  </th>
                  <td className="text-muted py-1.5">{g.label}</td>
                  <td className="py-1.5 text-right tabular-nums">{i.valueText}</td>
                  <td className="py-1.5 text-right tabular-nums">{i.shareText}</td>
                  {byDay && (
                    <td className="py-1.5 text-right tabular-nums">{i.day?.text ?? "—"}</td>
                  )}
                </tr>
              )),
            )}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
