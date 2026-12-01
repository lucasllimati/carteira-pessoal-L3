"use client";

import { useMemo, useState } from "react";

import { squarify } from "@/lib/treemap";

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
  items: { key: string; label: string; value: number; valueText: string; shareText: string }[];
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

  return (
    <figure aria-label={ariaLabel} className="flex flex-col gap-3">
      <ul className="text-muted flex flex-wrap gap-x-4 gap-y-1 text-xs" aria-hidden="true">
        {groups.map((g) => (
          <li key={g.key} className="flex items-center gap-2">
            <span className="size-2.5 rounded-sm" style={{ background: g.color }} />
            {g.label}
          </li>
        ))}
      </ul>
      <div
        aria-hidden="true"
        className="relative aspect-[20/11] w-full"
        onMouseLeave={() => setActive(null)}
      >
        {tiles.map((t) => {
          const big = t.width >= LABEL_MIN_W && t.height >= LABEL_MIN_H;
          return (
            <div
              key={t.id}
              onMouseEnter={() => setActive(t.id)}
              className={`absolute overflow-hidden rounded-[4px] text-xs ${big ? "p-1.5" : ""}`}
              style={{
                // 1px de cada lado: 2px de espaço entre blocos vizinhos, sem borda.
                left: `calc(${pct(t.left)} + 1px)`,
                top: `calc(${pct(t.top)} + 1px)`,
                width: `max(0px, calc(${pct(t.width)} - 2px))`,
                height: `max(0px, calc(${pct(t.height)} - 2px))`,
                background: `color-mix(in oklab, ${t.group.color} ${active === t.id ? 45 : 30}%, var(--surface))`,
              }}
            >
              {big && (
                <>
                  <span className="text-ink block truncate font-semibold">{t.item.label}</span>
                  <span className="text-ink block truncate tabular-nums">{t.item.shareText}</span>
                </>
              )}
            </div>
          );
        })}
        {current && (
          <div
            className="bg-ink text-bg pointer-events-none absolute z-10 min-w-40 -translate-x-1/2 -translate-y-full rounded-lg px-3 py-2 text-xs shadow-lg"
            style={{
              left: `clamp(5rem, ${current.left + current.width / 2}%, calc(100% - 5rem))`,
              top: pct(current.top),
            }}
          >
            <p className="font-semibold">
              {current.item.label} · {current.group.label}
            </p>
            <p className="tabular-nums">
              {current.item.valueText} · {current.item.shareText}
            </p>
          </div>
        )}
      </div>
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
                </tr>
              )),
            )}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
