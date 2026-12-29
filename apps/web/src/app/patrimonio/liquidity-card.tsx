"use client";

import Link from "next/link";
import { useState } from "react";

import { StatRow } from "@/components/charts/stat-row";
import { PercentInput } from "@/components/number-input";
import { BTN_LINK, CARD, CARD_TITLE, CHIP, FIELD, LABEL, NOTICE, SUBTITLE } from "@/components/ui";
import { percentOf, sumMoney } from "@/lib/decimal";
import { formatDate, formatMoney, formatShare, toChartNumber } from "@/lib/format";
import { parseDecimalInput } from "@/lib/forms";
import { monthsLabel } from "@/lib/insights";
import { type Liquidity, squeeze, SQUEEZES } from "@/lib/liquidity";

type Flow = { income: string | null; expense: string | null };
const MAX_MONTHS = 60;

/** Quanto dá para usar e quando, e por quanto tempo isso paga as contas num aperto. */
export function LiquidityCard({
  money,
  flow,
  incomplete,
  withoutDollars,
  hidden,
}: {
  money: Liquidity;
  flow: Flow;
  /** A reserva ou as contas não carregaram: os números saem menores. */
  incomplete: boolean;
  withoutDollars: boolean;
  hidden: boolean;
}) {
  if (money.total === "0.00") return null;
  const brl = (value: string) => formatMoney(value, "BRL", hidden);
  const tiers = [
    { name: "Hoje", note: "contas, reserva e caixinhas", amount: money.now, color: "bg-series-1" },
    {
      name: "Em poucos dias",
      note: "bolsa, exterior, Tesouro e cripto, vendendo ao preço do dia",
      amount: sumMoney([money.stocks, money.otherDays]),
      color: "bg-[var(--cat-1)]",
    },
    {
      name: "Prazo não informado",
      note: "renda fixa e fundos sem vencimento no cadastro",
      amount: money.unknown,
      color: "bg-[var(--cat-other)]",
    },
    {
      name: "Só no vencimento",
      note: "sair antes pode custar caro ou nem ser possível",
      amount: money.locked,
      color: "bg-series-2",
    },
  ].filter((tier) => toChartNumber(tier.amount) > 0);
  const whole = sumMoney(tiers.map((tier) => tier.amount));
  return (
    <section aria-labelledby="prazo" className={CARD}>
      <div>
        <h2 id="prazo" className={CARD_TITLE}>
          Quanto dá para usar, e quando
        </h2>
        <p className={SUBTITLE}>
          O mesmo patrimônio, separado pelo tempo até o dinheiro cair na conta.
        </p>
      </div>
      {incomplete && (
        <p className={NOTICE}>A reserva ou as contas não carregaram: os valores estão menores.</p>
      )}
      {withoutDollars && (
        <p className={NOTICE}>Sem a cotação do dólar agora, o que está em dólar ficou de fora.</p>
      )}
      <StatRow
        stats={[
          {
            label: "Dá para usar em poucos dias",
            value: brl(money.available),
            note: money.debts === "0.00" ? undefined : `já sem ${brl(money.debts)} de faturas`,
          },
          { label: "Hoje mesmo", value: brl(money.now) },
          { label: "Travado até o vencimento", value: brl(money.locked) },
        ]}
      />
      {!hidden && tiers.length > 1 && (
        <div aria-hidden="true" className="flex h-3 gap-0.5 overflow-hidden rounded-full">
          {tiers.map((tier) => (
            <span
              key={tier.name}
              className={tier.color}
              style={{ width: `${(toChartNumber(tier.amount) / toChartNumber(whole)) * 100}%` }}
            />
          ))}
        </div>
      )}
      <ul className="divide-line divide-y text-sm">
        {tiers.map((tier) => (
          <li key={tier.name} className="flex items-start justify-between gap-3 py-2.5">
            <span className="flex min-w-0 gap-2.5">
              <span
                aria-hidden="true"
                className={`mt-1.5 size-2.5 shrink-0 rounded-full ${tier.color}`}
              />
              <span>
                <span className="block font-medium">{tier.name}</span>
                <span className="text-muted">{tier.note}</span>
              </span>
            </span>
            <span className="shrink-0 text-right tabular-nums">
              <span className="block font-semibold">{brl(tier.amount)}</span>
              <span className="text-muted">
                {formatShare(percentOf(tier.amount, whole) ?? "0.0", hidden)}
              </span>
            </span>
          </li>
        ))}
      </ul>
      {money.list.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer font-medium">Quando o que está travado libera</summary>
          <ul className="divide-line mt-2 divide-y">
            {money.list.map((item, index) => (
              <li key={`${item.name}-${index}`} className="flex justify-between gap-3 py-2">
                <span className="min-w-0 break-words">
                  {item.name}
                  <span className="text-muted">
                    {item.until ? ` · ${formatDate(item.until)}` : " · veja em Reserva"}
                  </span>
                </span>
                <span className="shrink-0 tabular-nums">{brl(item.amount)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
      {money.unknown !== "0.00" && (
        <p className="text-muted text-sm">
          Ponha o vencimento em{" "}
          <Link href="/renda-fixa" className={BTN_LINK}>
            Renda fixa
          </Link>{" "}
          para o que está sem prazo entrar na conta certa.
        </p>
      )}
      <SqueezeTest money={money} flow={flow} hidden={hidden} />
    </section>
  );
}

function SqueezeTest({ money, flow, hidden }: { money: Liquidity; flow: Flow; hidden: boolean }) {
  const [draft, setDraft] = useState({ income: "30", expense: "0", market: "0", months: "6" });
  const brl = (value: string) => formatMoney(value, "BRL", hidden);
  const heading = (
    <div>
      <h3 className="font-semibold">Teste de aperto</h3>
      <p className="text-muted text-sm">
        E se a renda cair, os gastos subirem ou a bolsa cair, tudo ao mesmo tempo? É um teste, não
        uma previsão.
      </p>
    </div>
  );
  if (flow.expense === null)
    return (
      <div className="border-line flex flex-col gap-3 border-t pt-4">
        {heading}
        <p className="text-muted text-sm">
          Falta um mês fechado com gastos em{" "}
          <Link href="/financas" className={BTN_LINK}>
            Finanças
          </Link>{" "}
          para fazer a conta.
        </p>
      </div>
    );
  const pct = (text: string, max: number) => {
    const value = parseDecimalInput(text, 2);
    const hundredths = value === null ? NaN : Math.round(toChartNumber(value) * 100);
    return hundredths >= 0 && hundredths <= max * 100 ? hundredths : null;
  };
  const months = /^\d{1,2}$/.test(draft.months.trim()) ? Number(draft.months) : 0;
  const test = {
    incomeCut: pct(draft.income, 100),
    expenseUp: pct(draft.expense, 200),
    marketDrop: pct(draft.market, 100),
  };
  const result =
    test.incomeCut === null ||
    test.expenseUp === null ||
    test.marketDrop === null ||
    months < 1 ||
    months > MAX_MONTHS
      ? null
      : squeeze({ income: flow.income ?? "0.00", expense: flow.expense }, money, {
          incomeCut: test.incomeCut,
          expenseUp: test.expenseUp,
          marketDrop: test.marketDrop,
          months,
        });
  const field = (key: "income" | "expense" | "market", label: string) => (
    <label className={LABEL}>
      {label}
      <PercentInput
        value={draft[key]}
        onChange={(e) => setDraft({ ...draft, [key]: e.target.value })}
        className={FIELD}
      />
    </label>
  );
  return (
    <div className="border-line flex flex-col gap-4 border-t pt-4">
      {heading}
      <div role="group" aria-label="Apertos prontos" className="flex flex-wrap gap-2">
        {SQUEEZES.map(({ label, value }) => {
          const next = {
            income: String(value.incomeCut / 100),
            expense: String(value.expenseUp / 100),
            market: String(value.marketDrop / 100),
            months: String(value.months),
          };
          return (
            <button
              key={label}
              type="button"
              aria-pressed={JSON.stringify(next) === JSON.stringify(draft)}
              onClick={() => setDraft(next)}
              className={CHIP}
            >
              {label}
            </button>
          );
        })}
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {field("income", "Renda cai (%)")}
        {field("expense", "Gastos sobem (%)")}
        {field("market", "Bolsa cai (%)")}
        <label className={LABEL}>
          Por quantos meses
          <input
            inputMode="numeric"
            value={draft.months}
            maxLength={2}
            onChange={(e) => setDraft({ ...draft, months: e.target.value })}
            className={FIELD}
          />
        </label>
      </div>
      {result === null ? (
        <p role="status" className="text-muted text-sm">
          Use quedas de 0 a 100, gastos de 0 a 200 e de 1 a {MAX_MONTHS} meses.
        </p>
      ) : (
        <>
          <p role="status" className={`${NOTICE} font-medium`}>
            {hidden ? "Mostre os valores para ver o resultado." : verdictText(result, months, brl)}
          </p>
          <StatRow
            stats={[
              { label: "Renda no aperto", value: brl(result.income), note: "por mês" },
              { label: "Gastos no aperto", value: brl(result.expense), note: "por mês" },
              ...(result.verdict === "surplus"
                ? []
                : [
                    { label: "Falta por mês", value: brl(result.gap) },
                    {
                      label: "O dinheiro aguenta",
                      value: hidden ? "•••••" : monthsLabel(result.runway ?? "0.0"),
                      note: "com o que sai em poucos dias",
                    },
                  ]),
            ]}
          />
        </>
      )}
      <p className="text-muted text-sm">
        Renda e gastos são a média dos seus meses fechados. O que está travado ou sem prazo não
        entra. Imposto, custo de vender e renda fixa em dólar ficam fora da conta.
      </p>
    </div>
  );
}

function verdictText(
  result: ReturnType<typeof squeeze>,
  months: number,
  brl: (value: string) => string,
): string {
  const time = months === 1 ? "1 mês" : `${months} meses`;
  switch (result.verdict) {
    case "surplus":
      return `Ainda sobram ${brl(result.gap.replace("-", ""))} por mês: não precisa mexer em nada guardado.`;
    case "now":
      return `Aguenta ${time} só com o que está disponível hoje: usa ${brl(result.fromNow)}.`;
    case "days":
      return `Aguenta ${time}, mas precisa vender ${brl(result.fromDays)} em investimentos, além de ${brl(result.fromNow)} que já estão à mão.`;
    default:
      return `Não aguenta ${time}: faltariam ${brl(result.missing)} mesmo vendendo o que dá para vender em poucos dias.`;
  }
}
