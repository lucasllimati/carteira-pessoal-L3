/** Escolhas da tela de nota de corretagem: que lançamento recebe as taxas de cada linha. */
import type { NoteAssignment, NoteLine, NotePreview, NotesPreview } from "./api";
import { formatDate, formatMoney, formatQuantity } from "./format";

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

export const MAX_NOTE_FILES = 100;
const MAX_FILE_BYTES = 2 * 1024 * 1024;
const MAX_TOTAL_BYTES = 40 * 1024 * 1024;

/** Por que o envio não pode ir (os mesmos limites da API); `null` quando pode. */
export function batchLimit(files: { name: string; size: number }[]): string | null {
  if (files.length > MAX_NOTE_FILES) return `Escolha no máximo ${MAX_NOTE_FILES} arquivos por vez.`;
  const big = files.find((file) => file.size > MAX_FILE_BYTES);
  if (big) return `${big.name} passa de 2 MB.`;
  const total = files.reduce((sum, file) => sum + file.size, 0);
  return total > MAX_TOTAL_BYTES ? "Os arquivos juntos passam de 40 MB. Envie em partes." : null;
}

/** Os arquivos que voltam na gravação: os que a prévia conseguiu ler, na mesma ordem. */
export function readable<T>(files: T[], preview: NotesPreview): T[] {
  return files.filter((_, index) => preview.files[index]?.error === null);
}

export function tally(preview: NotesPreview): Record<NoteLine["status"], number> {
  const count = { matched: 0, ambiguous: 0, missing: 0 };
  for (const note of preview.notes) for (const line of note.lines) count[line.status] += 1;
  return count;
}

/** Nota que pede um olhar: tem negócio para escolher ou que não está na carteira. */
export const needsAttention = (note: NotePreview) =>
  note.applied || note.lines.some((line) => line.status !== "matched");

export function assignments(preview: NotesPreview, choices: Choices): NoteAssignment[] {
  return preview.notes.flatMap((note) =>
    note.lines.flatMap((_, index) => {
      const trade = choices[lineKey(note.key, index)];
      return trade ? [{ note: note.key, line: index, trade_id: trade }] : [];
    }),
  );
}

/** O que a prévia diz sobre o IRRF da nota (`amount` já formatado); `null` = nada a dizer. */
export function withheldText(
  note: Pick<NotePreview, "withheld" | "withheld_retained" | "lines">,
  amount: string,
): string | null {
  if (note.withheld === "0.00") {
    const sold = note.lines.some((line) => line.side === "sell");
    return note.withheld_retained && sold
      ? "A nota informa IRRF zero: as vendas dela ficam sem estimativa."
      : null;
  }
  return note.withheld_retained
    ? `IRRF retido: ${amount} (imposto adiantado: não entra no preço médio e abate o IR).`
    : `IRRF impresso: ${amount}. A nota não confirma que ele foi retido (não saiu do líquido, ou passa do que a lei manda reter), então a tela Imposto segue com a estimativa.`;
}

/** O que dizer de uma linha sem lançamento, pelo motivo que a API mandou. */
export function missingText(
  line: NoteLine,
  note: Pick<NotePreview, "trade_date" | "settlement_date">,
  hidden: boolean,
): string {
  // Sem código na nota, o casamento aceita qualquer ativo: não dá para nomear o da carteira.
  const kind = line.side === "buy" ? "compra" : "venda";
  const what = line.ticker ? `${kind} de ${line.ticker}` : kind;
  const days =
    note.settlement_date === note.trade_date
      ? formatDate(note.trade_date)
      : `${formatDate(note.trade_date)} (pregão) nem em ${formatDate(note.settlement_date)} (liquidação)`;
  switch (line.reason) {
    case "no_trades":
      return `A carteira em uso não tem nenhuma compra ou venda em ${days}. Importe o Excel da B3 desse período nesta carteira e leia a nota de novo.`;
    case "no_asset":
      return `Nesses dias a carteira tem outros negócios, mas nenhuma ${what}. Ela pode estar em outra carteira ou faltar no Excel da B3.`;
    case "different":
      return `Há ${what} nesses dias, mas não de ${formatQuantity(line.quantity, hidden)} a ${formatMoney(line.price, "BRL", hidden)}, como na nota. Confira o lançamento em Compras e vendas.`;
    case "taken":
      return "O lançamento que serviria já ficou com outra linha ou outra nota. Confira se a nota não está repetida.";
    default:
      return "Não achei este negócio na carteira. Importe o Excel da B3 desse período e leia a nota de novo.";
  }
}

/** Nada casou e a carteira não tinha negócio em nenhum dos dias: um aviso para o envio todo. */
export function missingSummary(preview: NotesPreview): string | null {
  const lines = preview.notes.flatMap((note) => note.lines);
  if (lines.length === 0 || lines.some((line) => line.reason !== "no_trades")) return null;
  const days = preview.notes.map((note) => note.trade_date).sort();
  return `Nenhum negócio destas notas está na carteira em uso. Importe primeiro o Excel da B3 (Movimentação ou Negociação) de ${formatDate(days[0])} a ${formatDate(days[days.length - 1])} nesta carteira, ou troque para a carteira certa, e leia as notas de novo.`;
}
