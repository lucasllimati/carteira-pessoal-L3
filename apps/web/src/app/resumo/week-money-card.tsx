"use client";

import { Card, CardHeader, Skeleton } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { subtractMoney } from "@/lib/decimal";
import { formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { moreOrLess } from "@/lib/month-average";
import { weekMoney, weekMonths } from "@/lib/weekly";

const load = async () => {
  const today = todayIso();
  const months = await Promise.all(weekMonths(today).map(api.getMonthDays));
  return weekMoney(months.flat(), today);
};

/** O que entrou e saiu de Finanças nos últimos 7 dias, contra uma semana comum. */
export function WeekMoneyCard({ hidden }: { hidden: boolean }) {
  const { state, reload } = useResource(load);
  if (state.kind === "loading") {
    return <Skeleton label="Somando os gastos da semana…" className="h-40" />;
  }
  if (state.kind === "error") {
    return <LoadError message={`Os gastos não carregaram: ${state.message}`} onRetry={reload} />;
  }
  return <WeekMoney money={state.data} hidden={hidden} />;
}

export function WeekMoney({
  money: { income, expense, usual },
  hidden,
}: {
  money: ReturnType<typeof weekMoney>;
  hidden: boolean;
}) {
  const show = (value: string) => formatMoney(value, "BRL", hidden);
  const change = usual === null ? null : moreOrLess(subtractMoney(expense, usual), show);
  const nothing = income === "0.00" && expense === "0.00";
  return (
    <Card labelledBy="gastos-semana">
      <CardHeader
        id="gastos-semana"
        title="Dinheiro do dia a dia na semana"
        action={{ label: "Ver lançamentos", href: "/financas?aba=lancamentos" }}
      />
      {nothing ? (
        <p className="text-muted text-sm">
          Nada lançado em Finanças nos últimos 7 dias. Se você usou a conta, falta importar o
          extrato.
        </p>
      ) : (
        <>
          <p className="font-display text-2xl font-semibold tabular-nums">Saiu {show(expense)}</p>
          <p className="text-muted text-sm">
            Entrou {show(income)}.
            {usual !== null &&
              !hidden &&
              ` ${change ? `São ${change} do que` : "Igual a"} uma semana comum sua (${show(usual)}, média das 4 anteriores).`}
          </p>
          <p className="text-muted text-xs">Só em reais e só o que já está em Finanças.</p>
        </>
      )}
    </Card>
  );
}
