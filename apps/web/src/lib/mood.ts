/** Medo e ganância em cripto: nomes das faixas e as comparações do quadro. */
import type { Mood, MoodDay } from "./api";

export const MOOD_LABEL: Record<Mood, string> = {
  extreme_fear: "Medo extremo",
  fear: "Medo",
  neutral: "Neutro",
  greed: "Ganância",
  extreme_greed: "Ganância extrema",
};

/** O índice há 7 e há 30 dias e há um ano, quando a série chega até lá. */
export function moodStats(days: MoodDay[]): { label: string; value: string; note: string }[] {
  return [
    { label: "Há 7 dias", back: 7 },
    { label: "Há 30 dias", back: 30 },
    { label: "Há um ano", back: 364 },
  ].flatMap(({ label, back }) => {
    const day = days.at(-1 - back);
    return day && days.length > back
      ? [{ label, value: String(day.value), note: MOOD_LABEL[day.mood] }]
      : [];
  });
}
