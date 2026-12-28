"use client";

import { useState } from "react";

import * as api from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { arrivedIncome, missingContribution } from "@/lib/income-arrived";
import { whenFree } from "@/lib/when-free";

import { Card, CardHeader } from "./card";
import { ClassPlan } from "./class-plan";
import { BTN_PRIMARY } from "./ui";
import { useResource } from "./use-resource";

/** O plano e o caixa à frente; sem o caixa, o aviso só não fala dele. */
const load = async () => {
  const plan = await whenFree(() => api.getContributionPlan());
  const ahead = await api.getCashAhead().catch(() => null);
  return { plan, ahead };
};

/** "O salário caiu": a renda do mês chegou e ainda falta aportar o combinado. Senão, some. */
export function SalaryCard({
  summary,
  hidden,
  quotes,
}: {
  summary: api.FinanceSummary;
  hidden: boolean;
  quotes: boolean;
}) {
  const income = arrivedIncome(summary);
  if (income === null) return null;
  return <Waiting income={income} month={summary.month} hidden={hidden} quotes={quotes} />;
}

function Waiting(props: { income: string; month: string; hidden: boolean; quotes: boolean }) {
  const { state } = useResource(load);
  if (state.kind !== "ready") return null;
  const found = missingContribution(state.data.plan, props.month);
  if (found === null) return null;
  return <SalaryNotice {...props} {...found} shortOn={state.data.ahead?.short_on ?? null} />;
}

export function SalaryNotice({
  income,
  missing,
  out = null,
  shortOn,
  hidden,
  quotes,
}: {
  income: string;
  missing: string;
  /** O que saiu dos investimentos no mês, já dentro do que falta. */
  out?: string | null;
  /** O dia em que o dinheiro das contas acaba, pelo que já está previsto. */
  shortOn: string | null;
  hidden: boolean;
  quotes: boolean;
}) {
  const [open, setOpen] = useState(false);
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <Card labelledBy="salario-titulo">
      <CardHeader
        id="salario-titulo"
        title="O dinheiro do mês entrou"
        subtitle={`Entraram ${money(income)}. Do aporte combinado, faltam ${money(missing)}${out ? `, contando ${money(out)} que saíram dos investimentos` : ""}.`}
      />
      {shortOn && (
        <p className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
          Pelas contas previstas, o saldo acaba em {formatDate(shortOn)}. Confira antes de aportar.
        </p>
      )}
      {open ? (
        <>
          <ClassPlan amount={missing} hidden={hidden} quotes={quotes} />
          <p className="text-muted text-xs">
            Segue as metas que você definiu. Não é recomendação de investimento.
          </p>
        </>
      ) : (
        <button type="button" onClick={() => setOpen(true)} className={`${BTN_PRIMARY} self-start`}>
          Ver o que comprar
        </button>
      )}
    </Card>
  );
}
