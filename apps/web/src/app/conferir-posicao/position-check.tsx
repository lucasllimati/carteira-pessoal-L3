"use client";

import Link from "next/link";
import { useCallback, useMemo, useState } from "react";

import { Pulse } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_LINK, CARD, CARD_TITLE, FIELD, LABEL, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatQuantity } from "@/lib/format";
import { count } from "@/lib/plural";
import { comparePositions, type Difference, readPasted } from "@/lib/position-check";

/** A quantidade de cada ativo no app contra a que a pessoa copiou da B3. Nada sai da tela. */
export function PositionCheck() {
  const { hidden } = usePortfolio();
  const load = useCallback(() => api.getPortfolio(false), []);
  const { state, reload } = useResource(load);
  const [text, setText] = useState("");
  const pasted = useMemo(() => readPasted(text), [text]);
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  if (state.kind === "loading") {
    return <Pulse label="Lendo suas posições…" className="bg-surface h-96 rounded-2xl" />;
  }
  const result = pasted.quantities.size > 0 ? comparePositions(state.data.positions, pasted) : null;
  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <h1 className="sr-only">Conferir posição com a B3</h1>
      <Link href="/carteira" className={`${BTN_LINK} self-start`}>
        Voltar para Posições
      </Link>
      <section aria-labelledby="colar" className={CARD}>
        <div>
          <h2 id="colar" className={CARD_TITLE}>
            Cole a sua posição
          </h2>
          <p className={SUBTITLE}>
            Na Área do Investidor da B3, baixe a Posição em Excel, abra, copie a tabela com o
            cabeçalho e cole aqui. Também serve uma lista simples: código e quantidade em cada
            linha. O texto não é enviado nem guardado.
          </p>
        </div>
        <label className={LABEL}>
          Posição na B3
          <textarea
            value={text}
            onChange={(event) => setText(event.target.value)}
            rows={8}
            spellCheck={false}
            placeholder={"ITSA4 100\nMXRF11 50"}
            className={`${FIELD} font-mono text-sm`}
          />
        </label>
        {pasted.ignored.length > 0 && (
          <details className="text-sm">
            <summary className="cursor-pointer font-medium">
              {count(pasted.ignored.length, "linha não lida", "linhas não lidas")}
            </summary>
            <ul className="text-muted">
              {pasted.ignored.slice(0, 20).map((line, index) => (
                <li key={index} className="break-words">
                  {hidden ? "••••" : line}
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>
      <div role="status">{result && <CheckResult {...result} hidden={hidden} />}</div>
    </div>
  );
}

export function CheckResult({
  same,
  different,
  hidden,
}: {
  same: number;
  different: Difference[];
  hidden: boolean;
}) {
  return (
    <section aria-labelledby="resultado" className={CARD}>
      <div>
        <h2 id="resultado" className={CARD_TITLE}>
          {different.length === 0
            ? "Tudo igual"
            : count(different.length, "ativo diferente", "ativos diferentes")}
        </h2>
        <p className={SUBTITLE}>
          {count(same, "ativo com a mesma quantidade", "ativos com a mesma quantidade")}. Só entram
          os da bolsa brasileira, na carteira em uso.
        </p>
      </div>
      {different.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-muted text-left">
              <tr>
                <th className="py-2 font-medium">Ativo</th>
                <th className="py-2 text-right font-medium">Na B3</th>
                <th className="py-2 text-right font-medium">No app</th>
                <th className="py-2 pl-4 font-medium">O que pode ser</th>
              </tr>
            </thead>
            <tbody className="divide-line divide-y">
              {different.map((item) => (
                <tr key={item.ticker}>
                  <td className="py-2.5 font-medium">
                    <Link
                      href={`/ativo?codigo=${encodeURIComponent(item.ticker)}`}
                      className="text-brand underline underline-offset-4"
                    >
                      {item.ticker}
                    </Link>
                  </td>
                  <td className="text-right tabular-nums">
                    {formatQuantity(String(item.there), hidden)}
                  </td>
                  <td className="text-right tabular-nums">
                    {formatQuantity(String(item.here), hidden)}
                  </td>
                  <td className="text-muted pl-4">{hint(item)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function hint({ there, here }: Difference): string {
  if (here === 0) return "Falta uma compra, ou o código mudou";
  if (there === 0) return "Falta uma venda, está emprestado ou o código mudou";
  return there > here
    ? "Falta uma compra, uma bonificação ou um desdobro"
    : "Falta uma venda ou um grupamento";
}
