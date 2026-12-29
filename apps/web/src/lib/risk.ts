/**
 * Risco simples da série de rentabilidade (plano 2026-12-11, 8.3): quanto está abaixo do
 * pico agora, a maior queda (do pico ao fundo) e quanto tempo levou para voltar ao pico,
 * e o pior período de 12 meses seguidos. Percentuais, não dinheiro: contas em `number`,
 * saída com 2 casas.
 */

type Point = { date: string; portfolio: string; drawdown: string };
type Month = { month: string; portfolio: string };

export type Drawdown = {
  pct: string;
  peak: string;
  trough: string;
  /** Primeiro dia de volta ao pico; `null` se ainda não voltou. */
  recovered: string | null;
  /** Dias corridos do pico até voltar a ele. */
  days: number | null;
};

export type RiskStats = {
  current: string;
  worst: Drawdown;
  worst12: { pct: string; from: string; to: string } | null;
  /** Menos de 12 meses de histórico: pouco tempo para comparar uma queda. */
  shortHistory: boolean;
};

const DAY = 86_400_000;

/**
 * Quanto um índice estava abaixo do próprio pico em cada dia (≤ 0), para comparar com a queda da
 * carteira. Dia sem dado fica sem ponto e não mexe no pico.
 */
export function underwater(values: (string | null)[]): (number | null)[] {
  let peak = 0;
  return values.map((text) => {
    if (text === null) return null;
    const value = Number(text);
    peak = Math.max(peak, value);
    return peak === 0 ? 0 : (value / peak - 1) * 100;
  });
}

/**
 * Há quanto tempo a carteira perde do CDI: desde o melhor momento dela contra ele, quanto ficou
 * para trás. `null` sem CDI; `pct` "0.00" = está no melhor momento.
 */
export function behindCdi(
  points: { date: string; portfolio: string; cdi: string | null }[],
): { pct: string; since: string } | null {
  let best = 0;
  let since = "";
  let now = 0;
  for (const { date, portfolio, cdi } of points) {
    if (cdi === null || Number(cdi) === 0) continue;
    now = Number(portfolio) / Number(cdi);
    if (now >= best) [best, since] = [now, date];
  }
  return best === 0 ? null : { pct: ((now / best - 1) * 100).toFixed(2), since };
}

function worstDrawdown(points: Point[]): Drawdown {
  let trough = 0;
  for (let i = 1; i < points.length; i++) {
    if (Number(points[i].drawdown) < Number(points[trough].drawdown)) trough = i;
  }
  let peak = 0;
  for (let i = 0; i <= trough; i++) {
    if (Number(points[i].portfolio) >= Number(points[peak].portfolio)) peak = i;
  }
  const top = Number(points[peak].portfolio);
  const back = points.slice(trough + 1).find((p) => Number(p.portfolio) >= top) ?? null;
  return {
    pct: Number(points[trough].drawdown).toFixed(2),
    peak: points[peak].date,
    trough: points[trough].date,
    recovered: back?.date ?? null,
    days: back ? Math.round((Date.parse(back.date) - Date.parse(points[peak].date)) / DAY) : null,
  };
}

function worstTwelve(months: Month[]): RiskStats["worst12"] {
  if (months.length < 12) return null;
  let best: RiskStats["worst12"] = null;
  let lowest = Infinity;
  for (let i = 0; i + 12 <= months.length; i++) {
    const window = months.slice(i, i + 12);
    const pct = (window.reduce((acc, m) => acc * (1 + Number(m.portfolio) / 100), 1) - 1) * 100;
    if (pct < lowest) {
      lowest = pct;
      best = { pct: pct.toFixed(2), from: window[0].month, to: window[11].month };
    }
  }
  return best;
}

/** `points` e `months` de `GET /portfolio/returns` sem `since` (o histórico inteiro). */
export function riskStats(points: Point[], months: Month[]): RiskStats | null {
  if (points.length === 0) return null;
  return {
    current: Number(points[points.length - 1].drawdown).toFixed(2),
    worst: worstDrawdown(points),
    worst12: worstTwelve(months),
    shortHistory: months.length < 12,
  };
}
