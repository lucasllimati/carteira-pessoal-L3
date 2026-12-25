import Link from "next/link";

import {
  criterionValue,
  healthScore,
  MIN_MEASURED,
  RULES,
  scoreLabel,
  type HealthInput,
} from "@/lib/health";

import { BTN_LINK, CARD, CARD_TITLE, SUBTITLE } from "./ui";

/**
 * Nota da saúde financeira (ideia C3), com cada critério, o alvo e o que mais aumenta a nota.
 * Sem nada para medir, não aparece; com pouco, diz o que falta. Oculto, some a nota.
 */
export function HealthCard({ input, hidden }: { input: HealthInput; hidden: boolean }) {
  const { score, measured, missing, next } = healthScore(input);
  if (measured.length === 0) return null;
  const needs = [...new Set(missing.map((key) => RULES[key].missing))];
  return (
    <section aria-labelledby="saude" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="saude" className={CARD_TITLE}>
            Saúde financeira
          </h2>
          <p className={SUBTITLE}>
            {score === null
              ? `A nota aparece com ${MIN_MEASURED} critérios medidos. Falta: ${needs.join("; ")}.`
              : "Uma nota de 0 a 100 para acompanhar com o tempo."}
          </p>
        </div>
        {score !== null && (
          <p className="sm:text-right">
            <span className="font-display text-3xl font-semibold tabular-nums">
              {hidden ? "•••••" : score}
            </span>
            {!hidden && (
              <>
                <span className="text-muted text-sm"> de 100</span>
                <span className="block text-sm font-medium">{scoreLabel(score)}</span>
              </>
            )}
          </p>
        )}
      </div>

      {score !== null && !hidden && (
        <>
          {next && (
            <p className="bg-mist rounded-xl p-3 text-sm">
              <strong>O que mais aumenta a nota:</strong> {RULES[next].step}{" "}
              <Link href={RULES[next].href} className={BTN_LINK}>
                Abrir
              </Link>
            </p>
          )}
          <ul className="flex flex-col gap-4">
            {measured.map((item) => {
              const rule = RULES[item.key];
              return (
                <li key={item.key} className="flex flex-col gap-1.5 text-sm">
                  <span className="flex flex-wrap justify-between gap-x-4">
                    <span className="font-medium">{rule.label}</span>
                    <span className="tabular-nums">
                      <strong>{criterionValue(item)}</strong>
                      <span className="text-muted"> · alvo {rule.target}</span>
                    </span>
                  </span>
                  <span className="flex items-center gap-3">
                    <span
                      aria-hidden="true"
                      className="bg-mist h-2 flex-1 overflow-hidden rounded-full"
                    >
                      <span
                        className="bg-brand block h-full rounded-full"
                        style={{ width: `${(item.points / rule.weight) * 100}%` }}
                      />
                    </span>
                    <span className="text-muted w-24 text-right text-xs tabular-nums">
                      {item.points} de {rule.weight} pontos
                    </span>
                  </span>
                </li>
              );
            })}
          </ul>
          {needs.length > 0 && (
            <p className="text-muted text-sm">
              A nota é só sobre o que deu para medir. Falta: {needs.join("; ")}.
            </p>
          )}
          <details className="text-sm">
            <summary className="cursor-pointer font-medium">Como é calculado</summary>
            <p className="text-muted mt-2 max-w-prose">
              Cada critério ganha pontos conforme chega perto do alvo, e a nota é a parte dos pontos
              possíveis que você tem. Renda e gastos são a média dos meses fechados de Finanças; as
              dívidas são as cadastradas em Finanças, e parcelas a partir de 30% da renda não dão
              pontos. ETF, fundo e Tesouro não contam como ativo concentrado. Os alvos são
              referências comuns, não uma regra nem uma recomendação de investimento.
            </p>
          </details>
        </>
      )}
    </section>
  );
}
