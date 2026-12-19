/** Escolhas da tela de nota de corretagem: que lançamento recebe as taxas de cada linha e
 * quais linhas sem lançamento viram lançamentos novos (ADR 0028). */
import type { NoteAssignment, NoteLine, NotePreview, NotesPreview } from "./api";
import { formatDate, formatMoney, formatQuantity } from "./format";

/** Por linha (`nota:índice`), o id do lançamento; vazio = não aplicar. */
export type Choices = Record<string, string>;

export const lineKey = (note: string, index: number) => `${note}:${index}`;

/** Por linha sem lançamento: se vira lançamento novo e com que código. */
export type Launch = { on: boolean; ticker: string };
export type Launches = Record<string, Launch>;

const TICKER = /^[A-Z0-9.-]{1,12}$/;
export const cleanTicker = (raw: string) => raw.trim().toUpperCase();
export const validTicker = (raw: string) => TICKER.test(cleanTicker(raw));

/** Cada linha que falta começa desmarcada, com o código sugerido (ou vazio). */
export function defaultLaunches(preview: NotesPreview): Launches {
  const launches: Launches = {};
  for (const note of preview.notes) {
    note.lines.forEach((line, index) => {
      if (line.status !== "missing") return;
      const ticker = line.suggested_ticker ?? line.ticker ?? "";
      launches[lineKey(note.key, index)] = { on: false, ticker };
    });
  }
  return launches;
}

/** Marca todas as linhas que faltam para lançar pela nota. */
export const launchAll = (launches: Launches): Launches =>
  Object.fromEntries(Object.entries(launches).map(([key, item]) => [key, { ...item, on: true }]));

const marked = (launches: Launches) => Object.values(launches).filter((item) => item.on);

/** Por que não dá para gravar os lançamentos marcados; `null` quando dá. */
export function launchProblem(launches: Launches): string | null {
  const missing = marked(launches).filter((item) => !validTicker(item.ticker)).length;
  if (missing === 0) return null;
  return missing === 1
    ? "Falta o código do ativo de 1 negócio marcado para lançar (ex.: PETR4)."
    : `Falta o código do ativo de ${missing} negócios marcados para lançar (ex.: PETR4).`;
}

/** O texto do botão de gravar. */
export function applyLabel(fees: number, launched: number): string {
  const one = (n: number, single: string, many: string) => `${n} ${n === 1 ? single : many}`;
  if (fees === 0 && launched === 0) return "Nada para aplicar";
  if (launched === 0) return `Aplicar taxas em ${one(fees, "lançamento", "lançamentos")}`;
  const created = `lançar ${one(launched, "negócio", "negócios")} pela nota`;
  if (fees === 0) return created.charAt(0).toUpperCase() + created.slice(1);
  return `Aplicar taxas em ${one(fees, "lançamento", "lançamentos")} e ${created}`;
}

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

export function assignments(
  preview: NotesPreview,
  choices: Choices,
  launches: Launches = {},
): NoteAssignment[] {
  return preview.notes.flatMap((note) =>
    note.lines.flatMap((_, index): NoteAssignment[] => {
      const key = lineKey(note.key, index);
      const trade = choices[key];
      if (trade) return [{ note: note.key, line: index, trade_id: trade }];
      const launch = launches[key];
      if (launch?.on && validTicker(launch.ticker)) {
        return [{ note: note.key, line: index, ticker: cleanTicker(launch.ticker) }];
      }
      return [];
    }),
  );
}

/** O lançamento casado ou oferecido está fora das datas da nota. */
export const NEAR_TEXT =
  "Este lançamento está até 5 dias fora das datas da nota (feriado ou extrato com outro dia). Confira se é o mesmo negócio.";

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
      return `A carteira em uso não tem nenhuma compra ou venda em ${days}, nem até 5 dias antes ou depois. Importe o Excel da B3 desse período nesta carteira, ou lance pela nota.`;
    case "no_asset":
      return `Nesses dias a carteira tem outros negócios, mas nenhuma ${what}. Ela pode estar em outra carteira ou faltar no Excel da B3. Se faltar, lance pela nota.`;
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
  return `Nenhum negócio destas notas está na carteira em uso. Se você tem o Excel da B3 (Movimentação ou Negociação) de ${formatDate(days[0])} a ${formatDate(days[days.length - 1])}, importe-o nesta carteira (ou troque para a carteira certa) e leia as notas de novo. Sem o Excel, use "Lançar pela nota" para criar as compras e vendas a partir das próprias notas.`;
}
