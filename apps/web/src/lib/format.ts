/**
 * Formatação centralizada. Nunca formate moeda inline nos componentes.
 * Valores chegam da API como string decimal (ex.: "1234.56") para não perder precisão;
 * a conversão para number acontece só aqui, para exibir.
 */
export type CurrencyCode = "BRL" | "USD";

const HIDDEN = "•••••";

const formatters: Record<CurrencyCode, Intl.NumberFormat> = {
  BRL: new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }),
  USD: new Intl.NumberFormat("pt-BR", { style: "currency", currency: "USD" }),
};

const quantityFormatter = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 8 });
const dateFormatter = new Intl.DateTimeFormat("pt-BR", { timeZone: "UTC" });

export function formatMoney(amount: string, currency: CurrencyCode, hidden = false): string {
  if (hidden) return HIDDEN;
  return formatters[currency].format(Number(amount));
}

/** "+R$ 10,00" ou "-R$ 10,00": para onde não cabem cor nem seta (a dica dos gráficos). */
export function formatSignedMoney(amount: string, currency: CurrencyCode, hidden = false): string {
  const text = formatMoney(amount, currency, hidden);
  return hidden || isNegative(amount) || Number(amount) === 0 ? text : `+${text}`;
}

export function formatQuantity(quantity: string, hidden = false): string {
  if (hidden) return HIDDEN;
  return quantityFormatter.format(Number(quantity));
}

const compactQuantityFormatter = new Intl.NumberFormat("pt-BR", {
  notation: "compact",
  maximumFractionDigits: 1,
});

// Abaixo de 10 o eixo de uma quantidade fracionária precisa das casas ("0,05", "0,075").
const smallQuantityFormatter = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 3 });

/** Quantidade curta para eixos de gráfico ("1,2 mil"). Só exibição. */
export function formatCompactQuantity(quantity: number, hidden = false): string {
  if (hidden) return HIDDEN;
  if (Math.abs(quantity) < 10) return smallQuantityFormatter.format(quantity);
  return compactQuantityFormatter.format(quantity);
}

const dayFormat = new Intl.DateTimeFormat("pt-BR", {
  weekday: "long",
  day: "numeric",
  month: "long",
  timeZone: "UTC",
});

/** Título de um dia numa lista: "Sexta-feira, 18 de dezembro". */
export function formatDay(isoDate: string): string {
  const text = dayFormat.format(new Date(`${isoDate}T00:00:00Z`));
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** "2026-01-15" → "15/01/2026" (data de negócio, sem fuso). */
export function formatDate(isoDate: string): string {
  return dateFormatter.format(new Date(`${isoDate}T00:00:00Z`));
}

const percentFormatter = new Intl.NumberFormat("pt-BR", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: "exceptZero",
});

const shareFormatter = new Intl.NumberFormat("pt-BR", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** Participação ("66.67" → "66,67%"): sem sinal, porque não é uma variação. */
export function formatShare(value: string, hidden = false): string {
  if (hidden) return HIDDEN;
  return `${shareFormatter.format(Number(value))}%`;
}

/** "20" → "+20,00%"; recebe o percentual já multiplicado por 100 (vem da API). */
export function formatPercent(value: string, hidden = false): string {
  if (hidden) return HIDDEN;
  return `${percentFormatter.format(Number(value))}%`;
}

export function isNegative(amount: string): boolean {
  return amount.trim().startsWith("-") && Number(amount) !== 0;
}

const MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const monthLongFormatter = new Intl.DateTimeFormat("pt-BR", {
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

/** "2026-10" → "out/26" (eixo dos gráficos). */
export function formatMonth(yearMonth: string): string {
  const [year, month] = yearMonth.split("-");
  return `${MONTHS[Number(month) - 1]}/${year.slice(2)}`;
}

/** "2026-10" → "outubro de 2026". */
export function formatMonthLong(yearMonth: string): string {
  return monthLongFormatter.format(new Date(`${yearMonth}-01T00:00:00Z`));
}

const compactFormatters: Record<CurrencyCode, Intl.NumberFormat> = {
  BRL: new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL",
    notation: "compact",
    maximumFractionDigits: 1,
  }),
  USD: new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "USD",
    notation: "compact",
    maximumFractionDigits: 1,
  }),
};

const moneyFormatters = (digits: number): Record<CurrencyCode, Intl.NumberFormat> => {
  const of = (currency: CurrencyCode) =>
    new Intl.NumberFormat("pt-BR", {
      style: "currency",
      currency,
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });
  return { BRL: of("BRL"), USD: of("USD") };
};
const wholeFormatters = moneyFormatters(0);
const centFormatters = moneyFormatters(2);

/** Valor curto para eixos de gráfico ("R$ 12,5 mil"). Só exibição. */
export function formatCompactMoney(amount: number, currency: CurrencyCode, hidden = false): string {
  if (hidden) return HIDDEN;
  // Abaixo de mil, "R$ 853,2" parece centavo cortado: inteiro a partir de 100, e centavos abaixo.
  const size = Math.abs(amount);
  if (size < 1000 && !Number.isInteger(amount))
    return (size >= 100 ? wholeFormatters : centFormatters)[currency].format(amount);
  return compactFormatters[currency].format(amount);
}

/** Rendimento por cota: de 2 a 4 casas (centavos quebrados importam). */
export function formatPerUnit(amount: string, currency: CurrencyCode, hidden = false): string {
  if (hidden) return HIDDEN;
  return new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency,
    minimumFractionDigits: 2,
    maximumFractionDigits: 4,
  }).format(Number(amount));
}

/** Converte a string decimal da API em número **só para desenhar** (altura de barra). */
export function toChartNumber(amount: string): number {
  const value = Number(amount);
  return Number.isFinite(value) ? value : 0;
}

/** Fechamento ou valor por cota para ler: 2 casas, ou 4 abaixo de 1. A fonte manda até 8. */
export function formatClose(amount: string, currency: CurrencyCode): string {
  const value = Number(amount);
  const decimals = Math.abs(value) >= 1 || value === 0 ? 2 : 4;
  return new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency,
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(value);
}

/**
 * Preço por unidade com as casas que vieram (2 a partir de R$ 1, 4 abaixo disso): o
 * mesmo número que vai para o campo do lançamento, sem arredondar de novo.
 */
export function formatPrice(amount: string, currency: CurrencyCode): string {
  const decimals = Math.min(Math.max((amount.split(".")[1] ?? "").length, 2), 8);
  return new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency,
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(Number(amount));
}
