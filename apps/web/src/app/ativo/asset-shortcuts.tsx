"use client";

import { useEffect, useState } from "react";

/** Os cartões da tela do ativo, pelo `id` do título, na ordem em que aparecem. */
const CARDS = [
  ["posicao-ativo", "Posição"],
  ["vendido-ativo", "Vendas"],
  ["evolucao-valor", "Evolução"],
  ["dados-do-fundo", "Informe do fundo"],
  ["balanco", "Balanço"],
  ["ganho-dolar", "Dólar"],
  ["quantidade-ativo", "Quantidade"],
  ["rentabilidade", "Rentabilidade"],
  ["proventos-ativo", "Proventos"],
  ["historico-publico", "Preço e histórico"],
  ["direitos", "Direitos"],
  ["por-que-comprei", "Por que comprei"],
  ["anotacoes-ativo", "Anotações"],
  ["cadastro-ativo", "Cadastro"],
  ["historico-ativo", "Lançamentos"],
] as const;

/**
 * Atalhos para cada parte da tela do ativo, que é longa. Só os cartões que existem: uns somem
 * sozinhos (sem direitos, por exemplo) e outros chegam depois, por isso a lista segue a página.
 */
export function AssetShortcuts() {
  const [found, setFound] = useState<readonly string[]>([]);
  useEffect(() => {
    const look = () => {
      const next = CARDS.map(([id]) => id as string).filter((id) => document.getElementById(id));
      setFound((old) => (old.join() === next.join() ? old : next));
    };
    look();
    const watcher = new MutationObserver(look);
    watcher.observe(document.querySelector("main") ?? document.body, {
      childList: true,
      subtree: true,
    });
    return () => watcher.disconnect();
  }, []);

  function go(id: string) {
    const title = document.getElementById(id);
    if (!title) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    // O cabeçalho fixo cobriria o título: a margem de rolagem deixa espaço para ele.
    title.style.scrollMarginTop = "7rem";
    title.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
    // O foco vai junto: o próximo Tab continua a partir do cartão.
    title.tabIndex = -1;
    title.focus({ preventScroll: true });
  }

  return (
    <nav
      aria-label="Partes desta tela"
      className="tabs-strip -my-2 flex min-h-11 gap-2 overflow-x-auto print:hidden"
    >
      {CARDS.filter(([id]) => found.includes(id)).map(([id, label]) => (
        <button
          key={id}
          type="button"
          onClick={() => go(id)}
          className="border-line text-muted hover:text-ink focus-visible:outline-brand my-1 min-h-9 shrink-0 rounded-full border px-3 text-sm whitespace-nowrap focus-visible:outline-2 focus-visible:-outline-offset-2"
        >
          {label}
        </button>
      ))}
    </nav>
  );
}
