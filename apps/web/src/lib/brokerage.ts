/** Escolhas da tela de nota de corretagem: que lançamento recebe as taxas de cada linha. */
import type { NoteAssignment, NotePreview, NotesPreview } from "./api";

/** Por linha (`nota:índice`), o id do lançamento; vazio = não aplicar. */
export type Choices = Record<string, string>;

export const lineKey = (note: string, index: number) => `${note}:${index}`;

/** Linhas que a B3 juntou num lançamento só (casadas ao mesmo): vão juntas. */
function groupOf(note: NotePreview, index: number): number[] {
  const line = note.lines[index];
  if (line.status !== "matched") return [index];
  return note.lines.flatMap((other, i) =>
    other.status === "matched" && other.trade_ids[0] === line.trade_ids[0] ? [i] : [],
  );
}

/** O que casou sozinho e, numa nota já aplicada, o que a linha ambígua tinha antes. */
export function defaultChoices(preview: NotesPreview): Choices {
  const choices: Choices = {};
  for (const note of preview.notes) {
    note.lines.forEach((line, index) => {
      choices[lineKey(note.key, index)] =
        line.status === "matched" ? line.trade_ids[0] : (line.previous_trade_id ?? "");
    });
  }
  return choices;
}

export function choose(
  preview: NotesPreview,
  choices: Choices,
  noteKey: string,
  index: number,
  tradeId: string,
): Choices {
  const note = preview.notes.find((item) => item.key === noteKey);
  if (!note) return choices;
  const next = { ...choices };
  for (const i of groupOf(note, index)) next[lineKey(noteKey, i)] = tradeId;
  return next;
}

/** Lançamentos já escolhidos por outras linhas (fora do grupo desta): não dá para repetir. */
export function takenElsewhere(
  preview: NotesPreview,
  choices: Choices,
  noteKey: string,
  index: number,
): Set<string> {
  const note = preview.notes.find((item) => item.key === noteKey);
  const own = new Set(note ? groupOf(note, index).map((i) => lineKey(noteKey, i)) : []);
  return new Set(
    Object.entries(choices).flatMap(([key, trade]) => (trade && !own.has(key) ? [trade] : [])),
  );
}

export function assignments(preview: NotesPreview, choices: Choices): NoteAssignment[] {
  return preview.notes.flatMap((note) =>
    note.lines.flatMap((_, index) => {
      const trade = choices[lineKey(note.key, index)];
      return trade ? [{ note: note.key, line: index, trade_id: trade }] : [];
    }),
  );
}
