import Link from "next/link";

import { assetHref } from "@/components/asset-link";
import type { CostGap } from "@/lib/api";
import { gapLines, TO_CHECK } from "@/lib/cost-gaps";
import { count } from "@/lib/plural";

const SHOWN = 6;

/** Etiqueta ao lado de um valor que muda quando o custo que falta entrar. O espaço separa o
 * texto para o leitor de tela ("Março de 2026 a conferir"). */
export function CheckTag() {
  return (
    <>
      {" "}
      <span className="bg-warn-bg text-warn-ink ml-1 rounded-full px-2 py-0.5 text-xs font-semibold">
        {TO_CHECK}
      </span>
    </>
  );
}

/**
 * Topo das três abas do imposto: as vendas sem todo o custo, com o link para corrigir. Sem
 * isto a pessoa copiaria e pagaria um valor errado sem saber (caso custos-002).
 * `declaration`: a aba também mostra a posição em 31/12, que pode estar menor.
 */
export function CostGapNotice({
  gaps,
  declaration = false,
}: {
  gaps: readonly CostGap[];
  declaration?: boolean;
}) {
  if (gaps.length === 0) return null;
  const lines = gapLines(gaps);
  const rest = lines.length - SHOWN;
  return (
    <section
      aria-labelledby={declaration ? "falta-custo-ano" : "falta-custo"}
      className="bg-warn-bg text-warn-ink flex flex-col gap-2 rounded-2xl p-4 text-sm"
    >
      <h2 id={declaration ? "falta-custo-ano" : "falta-custo"} className="font-semibold">
        Falta o custo de {count(gaps.length, "venda")}
      </h2>
      <p className="max-w-prose">
        A parte que falta conta como custo zero, então o lucro, o prejuízo a compensar e o imposto
        daqui estão errados, em geral com imposto a mais.
        {declaration &&
          gaps.some((gap) => gap.kind === "shortfall") &&
          " A posição em 31/12 também pode estar menor do que a real."}{" "}
        Corrija antes de pagar ou declarar.
      </p>
      <ul className="flex flex-col gap-1">
        {lines.slice(0, SHOWN).map((line) => (
          <li key={`${line.ticker}-${line.kind}`}>
            <Link
              href={assetHref(line.ticker)}
              className="font-semibold underline underline-offset-4"
            >
              {line.ticker}
            </Link>
            : {line.text}
          </li>
        ))}
      </ul>
      {rest > 0 && <p>E mais {count(rest, "ativo")}.</p>}
    </section>
  );
}
