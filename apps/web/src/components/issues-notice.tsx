"use client";

import Link from "next/link";
import { useCallback } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { describeIssue, sortIssues } from "@/lib/issues";
import { count } from "@/lib/plural";
import { whenFree } from "@/lib/when-free";

/**
 * Lançamento com valor ou preço estranho, em uma linha: é o que faz o patrimônio da Visão
 * geral parecer errado. Só esses dois tipos; o resto fica na central (Posições e Compras e
 * vendas). Falha ou nada a dizer: some (a central mostra o erro).
 */
export function IssuesNotice() {
  const { quotes, hidden } = usePortfolio();
  const load = useCallback(() => whenFree(() => api.getPortfolioIssues(quotes)), [quotes]);
  const issues = useResource(load);
  if (issues.state.kind !== "ready") return null;
  const odd = sortIssues(issues.state.data.items).filter(
    (i) => i.kind === "value_outlier" || i.kind === "price_outlier",
  );
  if (odd.length === 0) return null;
  return (
    <section
      aria-labelledby="lancamentos-estranhos"
      className="bg-warn-bg text-warn-ink flex flex-col gap-2 rounded-2xl p-4 text-sm"
    >
      <h2 id="lancamentos-estranhos" className="font-semibold">
        {count(
          odd.length,
          "lançamento parece errado e muda",
          "lançamentos parecem errados e mudam",
        )}{" "}
        os totais da carteira
      </h2>
      <p>
        {odd[0].ticker}: {describeIssue(odd[0], hidden).detail}
      </p>
      <Link href="/lancamentos" className="self-start font-semibold underline">
        Conferir e corrigir
      </Link>
    </section>
  );
}
