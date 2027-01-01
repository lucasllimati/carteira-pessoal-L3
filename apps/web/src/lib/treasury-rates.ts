/** Textos e grupos das taxas do Tesouro, e a taxa do preço teto. */
import type { TreasuryRate } from "./api";
import { toChartNumber } from "./format";
import { parseDecimalInput } from "./forms";

export type RateGroup = "ipca" | "prefixado" | "selic" | "future" | "coupon";

export const RATE_GROUPS: readonly { value: RateGroup; label: string; about: string }[] = [
  {
    value: "ipca",
    label: "IPCA+",
    about: "Paga a inflação mais a taxa: protege o poder de compra se você levar até o vencimento.",
  },
  {
    value: "prefixado",
    label: "Prefixado",
    about: "A taxa inteira é combinada hoje: você sabe quanto recebe no vencimento.",
  },
  {
    value: "selic",
    label: "Selic",
    about: "Acompanha a Selic mais a taxa: é o que menos oscila se você vender antes.",
  },
  {
    value: "future",
    label: "Renda+ e Educa+",
    about: "Paga a inflação mais a taxa, em parcelas mensais a partir de uma data.",
  },
  {
    value: "coupon",
    label: "Com juros semestrais",
    about: "Paga os juros a cada seis meses, com imposto em cada pagamento.",
  },
];

const GROUP: Record<string, RateGroup> = {
  ipca: "ipca",
  prefixado: "prefixado",
  selic: "selic",
  renda_mais: "future",
  educa_mais: "future",
};

/** Os títulos do grupo, do vencimento mais perto ao mais longe. */
export function ratesIn(items: TreasuryRate[], group: RateGroup): TreasuryRate[] {
  return items
    .filter((item) => (GROUP[item.bond] ?? "coupon") === group)
    .sort((a, b) => a.maturity.localeCompare(b.maturity) || a.name.localeCompare(b.name));
}

const INDEX: Record<string, string> = {
  ipca: "IPCA + ",
  ipca_juros: "IPCA + ",
  renda_mais: "IPCA + ",
  educa_mais: "IPCA + ",
  selic: "Selic + ",
  igpm_juros: "IGP-M + ",
};

export const rateText = (bond: string, rate: string) =>
  `${INDEX[bond] ?? ""}${rate.replace(".", ",")}%`;

const POINTS = new Intl.NumberFormat("pt-BR", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: "exceptZero",
});

/** Quanto a taxa mudou desde a data, em pontos; `null` sem a taxa de antes. */
export function rateMove(now: string, before: string | null): string | null {
  return before === null ? null : POINTS.format(toChartNumber(now) - toChartNumber(before));
}

/** Taxa do Tesouro mais o prêmio, no formato do campo ("10,41"); `null` com prêmio inválido. */
export function withPremium(rate: string, premium: string): string | null {
  const extra = parseDecimalInput(premium, 2);
  if (extra === null) return null;
  const cents = (value: string) => {
    const [whole, fraction = ""] = value.split(".");
    return Number(whole) * 100 + Number(fraction.slice(0, 2).padEnd(2, "0"));
  };
  return ((cents(rate) + cents(extra)) / 100).toFixed(2).replace(".", ",");
}
