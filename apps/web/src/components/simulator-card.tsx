"use client";

import { useDeferredValue, useMemo, useState } from "react";

import { MoneyInput, PercentInput } from "@/components/number-input";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { averageContribution } from "@/lib/contribution-plan";
import { currentMonth, shiftMonth } from "@/lib/finance";
import { formatMonthLong } from "@/lib/format";
import { simulatorRates } from "@/lib/planning";
import { pick } from "@/lib/plural";
import {
  defaultRates,
  type Goal,
  type RateKind,
  readSimulator,
  SCENARIOS,
  type SimulatorFields,
} from "@/lib/simulator-form";
import { whenFree } from "@/lib/when-free";

import { SavedScenarios } from "./saved-scenarios";
import { SimulatorField } from "./simulator-field";
import { SimulatorOptions } from "./simulator-options";
import { SimulatorResults } from "./simulator-results";
import { CARD, CARD_TITLE, FIELD, LABEL, SUBTITLE } from "./ui";

/** Os 12 meses fechados: o mês em curso está pela metade e puxaria a média para baixo. */
const loadContributions = () =>
  whenFree(() => api.getContributionPlan(shiftMonth(currentMonth(), -1)));
/** CDI e IPCA públicos; sem eles (ou com erro), o simulador usa exemplos e diz isso. */
const loadPremises = () => api.getMarketPremises().catch(() => null);

/** Junta a edição; um campo `undefined` volta ao valor de partida (some do objeto). */
function merged(
  now: Partial<SimulatorFields>,
  part: Partial<SimulatorFields>,
): Partial<SimulatorFields> {
  return Object.fromEntries(
    Object.entries({ ...now, ...part }).filter(([, value]) => value !== undefined),
  );
}

const GOALS: { value: Goal; label: string }[] = [
  { value: "amount", label: "Juntar um valor" },
  { value: "income", label: "Viver de renda" },
];

const RATE_BASE: Record<RateKind, (yearly: string) => string> = {
  yearly: (yearly) => yearly,
  cdi: () => "100",
  ipca: () => "6",
};

/**
 * Simulador: três cenários lado a lado, com aportes (reajustados, avulsos), retiradas,
 * inflação, taxa e imposto. Parte do patrimônio da carteira e da média de aportes, que
 * acompanham a tela até a pessoa mexer no campo. As contas ficam em `lib/scenario.ts`
 * (centavos exatos) e a leitura dos campos em `lib/simulator-form.ts`. Com os valores
 * ocultos, fica fechado: o ponto de partida é o patrimônio.
 */
export function SimulatorCard({
  startingPoint,
  hidden,
}: {
  startingPoint: string;
  hidden: boolean;
}) {
  const [edited, setEdited] = useState<Partial<SimulatorFields>>({});
  const { state: contributions } = useResource(loadContributions);
  const { state: premisesState } = useResource(loadPremises);
  const premises = premisesState.kind === "ready" ? premisesState.data : null;
  const market = simulatorRates(premises);
  const average =
    contributions.kind === "ready"
      ? averageContribution(contributions.data.find((c) => c.currency === "BRL")?.months ?? [])
      : null;

  const goal = edited.goal ?? "amount";
  const rateKind = edited.rateKind ?? "yearly";
  const inflation = edited.inflation ?? market.inflation;
  const base = edited.base ?? RATE_BASE[rateKind](market.yearly);
  const fields: SimulatorFields = {
    start: startingPoint.replace(".", ","),
    monthly: average ? average.perMonth.replace(".", ",") : "1000",
    target: goal === "amount" ? "1000000" : "5000",
    years: "20",
    raise: inflation,
    fee: "",
    tax: "regressive",
    withdraw: "",
    withdrawYear: "",
    keepInvesting: false,
    volatility: "10",
    oneOffs: [],
    ...defaultRates(rateKind, base),
    ...edited,
    goal,
    rateKind,
    inflation,
    base,
  };
  const set = (part: Partial<SimulatorFields>) => setEdited((now) => merged(now, part));

  const cdi = premises?.cdi_annual_pct ?? null;
  // A conta roda fora da digitação. Chave em texto: só muda quando um campo muda.
  const deferredKey = useDeferredValue(JSON.stringify(fields));
  const { errors } = readSimulator(fields, cdi);
  const input = useMemo(
    () => readSimulator(JSON.parse(deferredKey) as SimulatorFields, cdi).input,
    [deferredKey, cdi],
  );

  if (hidden) {
    return (
      <section aria-labelledby="simulador" className={CARD}>
        <h2 id="simulador" className={CARD_TITLE}>
          Simulador
        </h2>
        <p className="text-muted text-sm">
          Escondido junto com os valores. Toque no olho no topo (&quot;Mostrar valores&quot;) para
          simular.
        </p>
      </section>
    );
  }

  return (
    <>
      <section aria-labelledby="simulador" className={CARD}>
        <div className="flex flex-col gap-1">
          <h2 id="simulador" className={CARD_TITLE}>
            Simulador
          </h2>
          <p className={SUBTITLE}>Mude os números e compare três cenários lado a lado.</p>
        </div>
        <fieldset className="flex flex-wrap gap-4 text-sm">
          <legend className="sr-only">Objetivo</legend>
          {GOALS.map((option) => (
            <label key={option.value} className="flex min-h-11 items-center gap-2 sm:min-h-8">
              <input
                type="radio"
                name="simulador-objetivo"
                checked={goal === option.value}
                onChange={() => set({ goal: option.value, target: undefined })}
                className="accent-brand size-4"
              />
              {option.label}
            </label>
          ))}
        </fieldset>
        <div className="grid grid-cols-2 items-end gap-3 lg:grid-cols-4">
          <SimulatorField label="Hoje você tem (R$)" error={errors?.start}>
            {(a11y) => (
              <MoneyInput
                {...a11y}
                value={fields.start}
                onChange={(e) => set({ start: e.target.value })}
                className={FIELD}
              />
            )}
          </SimulatorField>
          <SimulatorField label="Aporte por mês (R$)" error={errors?.monthly}>
            {(a11y) => (
              <MoneyInput
                {...a11y}
                value={fields.monthly}
                onChange={(e) => set({ monthly: e.target.value })}
                className={FIELD}
              />
            )}
          </SimulatorField>
          <SimulatorField
            label={goal === "income" ? "Renda por mês (R$)" : "Meta (R$)"}
            error={errors?.target}
          >
            {(a11y) => (
              <MoneyInput
                {...a11y}
                value={fields.target}
                onChange={(e) => set({ target: e.target.value })}
                className={FIELD}
              />
            )}
          </SimulatorField>
          <SimulatorField label="Prazo (anos)" error={errors?.years}>
            {(a11y) => (
              <input
                {...a11y}
                inputMode="numeric"
                maxLength={2}
                value={fields.years}
                onChange={(e) => set({ years: e.target.value })}
                className={FIELD}
              />
            )}
          </SimulatorField>
        </div>
        <fieldset className="grid grid-cols-2 items-end gap-3 lg:grid-cols-4">
          <legend className="sr-only">Rendimento de cada cenário</legend>
          <label className={LABEL}>
            Rendimento em
            <select
              value={rateKind}
              onChange={(e) =>
                set({
                  rateKind: e.target.value as RateKind,
                  low: undefined,
                  base: undefined,
                  high: undefined,
                })
              }
              className={FIELD}
            >
              <option value="yearly">% ao ano</option>
              {cdi !== null && <option value="cdi">% do CDI</option>}
              <option value="ipca">IPCA + % ao ano</option>
            </select>
          </label>
          {SCENARIOS.map(({ key, name }) => (
            <SimulatorField key={key} label={`${name} (%)`} error={errors?.[key]}>
              {(a11y) => (
                <PercentInput
                  {...a11y}
                  value={fields[key]}
                  onChange={(e) => set({ [key]: e.target.value })}
                  className={FIELD}
                />
              )}
            </SimulatorField>
          ))}
        </fieldset>
        <SimulatorOptions fields={fields} errors={errors ?? {}} onChange={set} />
        <details className="text-sm">
          <summary className="text-brand focus-visible:outline-brand flex min-h-11 cursor-pointer items-center font-medium focus-visible:outline-2 sm:min-h-8">
            De onde vêm os números e o que a conta considera
          </summary>
          <ul className="text-muted flex max-w-prose list-disc flex-col gap-1.5 pt-1 pl-5">
            <li>
              Hoje você tem: o patrimônio da carteira. Ele entra como se não tivesse ganho a
              tributar.
            </li>
            <li>
              Aporte:{" "}
              {average
                ? `a sua média ${pick(average.months, "do último mês fechado", `dos últimos ${average.months} meses fechados`)}, com bolsa e renda fixa, menos vendas e resgates.`
                : "R$ 1.000 é só um exemplo, porque não deu para calcular a sua média."}
            </li>
            <li>
              {market.source === "market"
                ? `Rendimento base: o CDI de agora (${market.yearly}% ao ano). Inflação: o IPCA dos 12 meses até ${market.ipcaUntil ? formatMonthLong(market.ipcaUntil) : "o último mês"} (${market.inflation}%).`
                : market.source === "cdi"
                  ? `Rendimento base: o CDI de agora (${market.yearly}% ao ano). O IPCA não veio do Banco Central, então a inflação começa em 0%.`
                  : "Rendimento base: 10% ao ano é só um exemplo, porque o CDI e o IPCA não vieram do Banco Central."}
            </li>
            <li>Conservador e otimista: só uma distância fixa da base, para você ajustar.</li>
            <li>
              Imposto: cobrado no resgate, sobre o rendimento de cada aporte. Em ações, sem usar a
              isenção de vendas até R$ 20 mil no mês.
            </li>
            <li>É uma estimativa, não uma promessa nem recomendação de investimento.</li>
          </ul>
        </details>
      </section>
      {errors === null && input && <SimulatorResults input={input} goal={goal} />}
      <SavedScenarios fields={fields} valid={errors === null} cdi={cdi} onOpen={setEdited} />
    </>
  );
}
