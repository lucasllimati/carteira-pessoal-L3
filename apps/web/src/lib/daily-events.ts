/**
 * A busca de eventos da B3 que roda sozinha (ADR 0048), só com as cotações ligadas: uma por dia,
 * pessoa e carteira para o lembrete da Visão geral. Fica na memória da aba, nunca no navegador.
 */
import { type EventSearch, searchCorporateEvents } from "./api";
import { getActivePortfolio } from "./active-portfolio";
import { todayIso } from "./forms";
import { formatDate } from "./format";
import { count } from "./plural";
import type { Reminder } from "./reminders";

let kept: { key: string; found: Promise<EventSearch> } | null = null;
let running: { key: string; found: Promise<EventSearch> } | null = null;

const keyOf = (email: string) => `${todayIso()}|${email}|${getActivePortfolio() ?? ""}`;

/** Sempre pergunta de novo, menos se já houver uma busca em andamento: a API recusa duas. */
export function searchEvents(email: string): Promise<EventSearch> {
  const key = keyOf(email);
  if (running?.key === key) return running.found;
  const mine = { key, found: searchCorporateEvents() };
  running = mine;
  kept = mine;
  // Falhou, ou a B3 não respondeu tudo: a próxima tela tenta outra vez.
  const done = (complete: boolean) => {
    if (running === mine) running = null;
    if (!complete && kept === mine) kept = null;
  };
  mine.found.then(
    (found) => done(found.official),
    () => done(false),
  );
  return mine.found;
}

/** A de hoje, se já foi feita. */
export function dailyEvents(email: string): Promise<EventSearch> {
  return kept?.key === keyOf(email) ? kept.found : searchEvents(email);
}

/** Depois de mudar um evento, o lembrete confere de novo. */
export function forgetDailyEvents(): void {
  kept = null;
}

const HREF = "/lancamentos#eventos";

/** O que espera a confirmação da pessoa e as subscrições com prazo aberto. */
export function eventReminders(found: EventSearch): Reminder[] {
  const waiting = found.items.length + found.costs.filter((c) => c.unit_cost !== null).length;
  return [
    ...(waiting > 0
      ? [
          {
            id: "events",
            text: `${count(waiting, "evento")} da B3 para confirmar`,
            href: HREF,
          },
        ]
      : []),
    ...found.offers.map((offer) => ({
      id: `offer:${offer.ticker}:${offer.last_day}`,
      text: `Subscrição de ${offer.ticker} aberta até ${formatDate(offer.last_day)}`,
      href: HREF,
    })),
  ];
}
