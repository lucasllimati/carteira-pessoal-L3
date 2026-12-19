/** Escolhas da tela de nota de corretagem: que lançamento recebe as taxas de cada linha,
 * quais linhas sem lançamento viram lançamentos novos e quais, ligadas à mão a um lançamento
 * com outra quantidade ou preço, o corrigem com os valores da nota (ADR 0028). */
import type { NoteAssignment, NoteLine, NotePreview, NotesPreview, NoteTradeOption } from "./api";
import { formatDate, formatMoney, formatQuantity } from "./format";

/** Por linha (`nota:índice`), o id do lançamento; vazio = não aplicar. */
export type Choices = Record<string, string>;

export const lineKey = (note: string, index: number) => `${note}:${index}`;

/** Por linha sem lançamento: se vira lançamento novo e com que código. */
export type Launch = { on: boolean; ticker: string };
export type Launches = Record<string, Launch>;

/** Por linha ligada à mão: se o lançamento passa a ter a quantidade e o preço da nota. */
export type Adjusts = Record<string, boolean>;

const TICKER = /^[A-Z0-9.-]{1,12}$/;
export const cleanTicker = (raw: string) => raw.trim().toUpperCase();
export const validTicker = (raw: string) => TICKER.test(cleanTicker(raw));

/** Cada linha que falta começa desmarcada, com o código sugerido (ou vazio). */
export function defaultLaunches(preview: NotesPreview): Launches {
  const launches: Launches = {};
  for (const note of preview.notes) {
    note.lines.forEach((line, index) => {
      // Direito de subscrição ainda não vira lançamento: a carteira não guarda essa posição.
      if (line.status !== "missing" || line.reason === "rights") return;
      const ticker = line.suggested_ticker ?? line.ticker ?? "";
      launches[lineKey(note.key, index)] = { on: false, ticker };
    });
  }
  return launches;
}

/** Marca para lançar pela nota as linhas que faltam, menos as ligadas a um lançamento. */
export const launchAll = (launches: Launches, choices: Choices = {}): Launches =>
  Object.fromEntries(
    Object.entries(launches).map(([key, item]) => [key, { ...item, on: !choices[key] }]),
  );

/** As linhas marcadas para lançar (a ligada a um lançamento não vira lançamento novo). */
const marked = (launches: Launches, choices: Choices = {}) =>
  Object.entries(launches).flatMap(([key, item]) => (item.on && !choices[key] ? [item] : []));

/** As linhas que faltam e ainda não têm destino: nem lançar, nem ligar. */
export const unhandled = (launches: Launches, choices: Choices = {}) =>
  Object.entries(launches).filter(([key, item]) => !item.on && !choices[key]).length;

/** Por que não dá para gravar os lançamentos marcados; `null` quando dá. */
export function launchProblem(launches: Launches, choices: Choices = {}): string | null {
  const missing = marked(launches, choices).filter((item) => !validTicker(item.ticker)).length;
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
  adjusts: Adjusts = {},
): NoteAssignment[] {
  return preview.notes.flatMap((note) =>
    note.lines.flatMap((line, index): NoteAssignment[] => {
      const key = lineKey(note.key, index);
      const trade = choices[key];
      if (trade && line.status === "missing" && adjusts[key]) {
        return [{ note: note.key, line: index, trade_id: trade, adjust: true }];
      }
      if (trade) return [{ note: note.key, line: index, trade_id: trade }];
      const launch = launches[key];
      if (launch?.on && validTicker(launch.ticker)) {
        return [{ note: note.key, line: index, ticker: cleanTicker(launch.ticker) }];
      }
      return [];
    }),
  );
}

/** O que muda no lançamento ligado à mão se ele levar os valores da nota; `null` = nada. */
export function adjustText(
  line: Pick<NoteLine, "quantity" | "price">,
  trade: Pick<NoteTradeOption, "quantity" | "price">,
  hidden: boolean,
): string | null {
  if (
    Number(line.quantity) === Number(trade.quantity) &&
    Number(line.price) === Number(trade.price)
  )
    return null;
  const values = (quantity: string, price: string) =>
    `${formatQuantity(quantity, hidden)} a ${formatMoney(price, "BRL", hidden)}`;
  return `O lançamento passa de ${values(trade.quantity, trade.price)} para ${values(line.quantity, line.price)}, como na nota.`;
}

/** Corrigir com os valores da nota só quando a linha tem o código e ele é o do lançamento. */
export const canAdjust = (line: Pick<NoteLine, "ticker">, trade: Pick<NoteTradeOption, "ticker">) =>
  line.ticker !== null && line.ticker === trade.ticker;

/** O que ficou de fora de uma nota aplicada; `null` = nada. */
export function pendingText(note: { left_out: number; rights_left_out: number }): string | null {
  if (note.left_out === 0) return null;
  const one = note.left_out === 1;
  const what = one ? "1 negócio ficou de fora" : `${note.left_out} negócios ficaram de fora`;
  const rights =
    note.rights_left_out > 0
      ? ` (${note.rights_left_out} ${note.rights_left_out === 1 ? "direito ou recibo" : "direitos ou recibos"} de subscrição)`
      : "";
  return `${what}${rights}. Para ${one ? "incluí-lo" : "incluí-los"}, leia a nota de novo depois de ${one ? "lançá-lo" : "lançá-los"}.`;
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
      return `Há ${what} nesses dias, mas não de ${formatQuantity(line.quantity, hidden)} a ${formatMoney(line.price, "BRL", hidden)}, como na nota. Se for o mesmo negócio, escolha o lançamento abaixo: ele leva as taxas e, se você marcar, também a quantidade e o preço da nota.`;
    case "rights":
      return "É um direito ou recibo de subscrição, e a carteira ainda não guarda essa posição. A nota entra sem esta linha e fica marcada como pendente para você corrigir depois.";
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
