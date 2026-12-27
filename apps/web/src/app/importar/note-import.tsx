"use client";

import { useConfirm } from "@/components/confirm-dialog";
import { useEffect, useId, useRef, useState } from "react";

import { LoadError } from "@/components/load-error";
import { PasswordInput } from "@/components/password-input";
import { usePortfolio } from "@/components/portfolio-provider";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { NoteLine, NotePreview, NotesPreview, NoteTradeOption, SavedNote } from "@/lib/api";
import {
  adjustText,
  applyLabel,
  canAdjust,
  assignments,
  batchLimit,
  choose,
  defaultChoices,
  defaultLaunches,
  launchAll,
  launchProblem,
  lineKey,
  NEAR_TEXT,
  missingSummary,
  missingText,
  needsAttention,
  pendingText,
  readable,
  takenElsewhere,
  tally,
  unhandled,
  withheldText,
  type Adjusts,
  type Choices,
  type Launch,
  type Launches,
} from "@/lib/brokerage";
import { formatDate, formatMoney, formatQuantity } from "@/lib/format";
import { count as quantity, pick } from "@/lib/plural";
import { CARD, ROW_ACTION } from "@/components/ui";

type Loaded = {
  files: File[];
  preview: NotesPreview;
  choices: Choices;
  launches: Launches;
  adjusts: Adjusts;
};

const SAVED_SHOWN = 8; // as demais notas aplicadas ficam atrás de "Mostrar todas"
const COLLAPSE_FROM = 4; // a partir daqui, nota sem pendência vem fechada

function appliedMessage(done: api.NotesApplied, unread: string[]): string {
  const moved =
    done.redated > 0 ? ` ${done.redated} passaram da data de liquidação para a do pregão.` : "";
  const kept = done.dates_kept
    ? " Em outros a data ficou como estava, porque o pregão deixaria uma venda antes da compra. " +
      "Importar o Excel de Negociação da B3 acerta todas."
    : "";
  const left = unread.length > 0 ? ` Ficaram sem ler: ${unread.join(", ")}.` : "";
  const created =
    done.created > 0
      ? ` ${quantity(done.created, "negócio lançado", "negócios lançados")} pela nota, já com as taxas.`
      : "";
  const adjusted =
    done.adjusted > 0
      ? ` ${quantity(done.adjusted, "lançamento ficou", "lançamentos ficaram")} com a quantidade e o preço da nota.`
      : "";
  return `Taxas de ${quantity(done.notes, "nota")} gravadas em ${quantity(done.trades, "lançamento")}.${created}${adjusted}${moved}${kept}${left}`;
}

function undoneMessage(done: api.NoteUndone): string {
  const kept = done.kept > 0 ? ` ${done.kept} ficaram como você corrigiu.` : "";
  const removed =
    done.removed > 0
      ? ` ${quantity(done.removed, "lançamento criado pela nota saiu", "lançamentos criados pela nota saíram")}.`
      : "";
  return `Nota desfeita: ${quantity(done.restored, "lançamento voltou ao que era", "lançamentos voltaram ao que eram")}.${removed}${kept}`;
}

/** `incoming`: a nota que veio da pasta escolhida, já no lugar do arquivo. */
export function NoteImport({ incoming = null }: { incoming?: File | null }) {
  const ask = useConfirm();
  const { offline, hidden, refresh } = usePortfolio();
  const [files, setFiles] = useState<File[]>(incoming ? [incoming] : []);
  const [formVersion, setFormVersion] = useState(0);
  const [password, setPassword] = useState("");
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const saved = useResource(api.listNotes);
  const id = useId();
  const section = useRef<HTMLElement>(null);
  const limit = batchLimit(files);

  useEffect(() => {
    if (incoming) section.current?.scrollIntoView({ block: "start" });
  }, [incoming]);

  async function run(label: string, task: () => Promise<void>) {
    setBusy(label);
    setError(null);
    setMessage(null);
    try {
      await task();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Erro inesperado.");
    } finally {
      setBusy(null);
    }
  }

  function read(event: React.FormEvent) {
    event.preventDefault();
    if (files.length === 0 || limit) return;
    void run(files.length > 1 ? `Lendo ${files.length} arquivos…` : "Lendo a nota…", async () => {
      setLoaded(null);
      const preview = await api.previewNotes(files, password);
      setLoaded({
        files,
        preview,
        choices: defaultChoices(preview),
        launches: defaultLaunches(preview),
        adjusts: {},
      });
    });
  }

  function apply() {
    if (!loaded) return;
    const chosen = assignments(loaded.preview, loaded.choices, loaded.launches, loaded.adjusts);
    void run("Gravando…", async () => {
      const done = await api.applyNotes(readable(loaded.files, loaded.preview), password, chosen);
      const unread = loaded.files.filter((_, index) => loaded.preview.files[index]?.error);
      setLoaded(null);
      setFiles([]);
      setPassword("");
      setFormVersion((version) => version + 1);
      setMessage(
        appliedMessage(
          done,
          unread.map((file) => file.name),
        ),
      );
      await Promise.all([refresh(), saved.reload()]);
    });
  }

  async function undo(note: SavedNote) {
    const question =
      `Desfazer a nota ${note.number}? As taxas e as datas voltam ao que eram, e as compras e ` +
      "vendas lançadas pela nota saem. O que você corrigiu depois fica como está.";
    if (!(await ask(question, { confirmLabel: "Desfazer", title: "Desfazer nota" }))) return;
    void run("Desfazendo a nota…", async () => {
      const done = await api.undoNote(note.id);
      setLoaded(null);
      setMessage(undoneMessage(done));
      await Promise.all([refresh(), saved.reload()]);
    });
  }

  return (
    <section ref={section} aria-labelledby={`${id}-title`} className={`${CARD} scroll-mt-20`}>
      <div>
        <h2 id={`${id}-title`} className="font-display text-lg font-semibold">
          Notas de corretagem (PDF)
        </h2>
        <p className="text-muted mt-1 max-w-prose text-sm">
          Coloca as taxas das notas nas compras e vendas que já estão na carteira, o que acerta o
          preço médio. Pode escolher vários arquivos de uma vez. O ideal é importar antes o Excel da
          B3 do mesmo período; o que não estiver na carteira dá para lançar pela própria nota. Os
          PDFs não são guardados.
        </p>
      </div>
      <form onSubmit={read} className="grid items-start gap-3 sm:grid-cols-2">
        <label className={LABEL}>
          Arquivos das notas
          <input
            key={formVersion}
            type="file"
            multiple
            accept="application/pdf,.pdf"
            disabled={offline}
            onChange={(event) => {
              setFiles(Array.from(event.target.files ?? []));
              setLoaded(null);
              setError(null);
              setMessage(null);
            }}
            className={FIELD}
          />
          {incoming && files[0] === incoming && (
            <span className="text-muted text-xs font-normal break-words">
              Da pasta: {incoming.name}
            </span>
          )}
        </label>
        <div className={LABEL}>
          <label htmlFor={`${id}-password`}>Senha do PDF (se pedir)</label>
          <PasswordInput
            id={`${id}-password`}
            autoComplete="off"
            maxLength={128}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            aria-describedby={`${id}-hint`}
            className={FIELD}
          />
          <span id={`${id}-hint`} className="text-muted text-xs font-normal">
            A mesma senha vale para todos os arquivos. Só serve para abri-los e não é guardada.
          </span>
        </div>
        <button
          type="submit"
          className={`${PRIMARY} justify-self-start`}
          disabled={files.length === 0 || limit !== null || offline || busy !== null}
        >
          {files.length > 1 ? `Ler ${files.length} arquivos` : "Ler nota"}
        </button>
      </form>
      {/* Fica sempre na árvore (o leitor de tela precisa dela antes do aviso); vazia, anula o vão. */}
      <div aria-live="polite" className="flex flex-col gap-2 text-sm empty:-mt-4">
        {busy && <p className="text-muted animate-pulse">{busy}</p>}
        {(error ?? limit) && (
          <p role="alert" className="border-loss/40 text-loss rounded-xl border p-3">
            {error ?? limit}
          </p>
        )}
        {message && <p className="bg-mist rounded-xl p-3">{message}</p>}
      </div>
      {loaded && (
        <Preview
          loaded={loaded}
          hidden={hidden}
          busy={busy !== null}
          onChoose={(note, index, trade) =>
            setLoaded({
              ...loaded,
              choices: choose(loaded.preview, loaded.choices, note, index, trade),
            })
          }
          onLaunch={(key, launch) =>
            setLoaded({ ...loaded, launches: { ...loaded.launches, [key]: launch } })
          }
          onAdjust={(key, on) =>
            setLoaded({ ...loaded, adjusts: { ...loaded.adjusts, [key]: on } })
          }
          onLaunchAll={() =>
            setLoaded({ ...loaded, launches: launchAll(loaded.launches, loaded.choices) })
          }
          onApply={apply}
        />
      )}
      {saved.state.kind === "error" && (
        <LoadError message={saved.state.message} onRetry={saved.reload} />
      )}
      {saved.state.kind === "ready" && saved.state.data.length > 0 && (
        <SavedNotes notes={saved.state.data} hidden={hidden} busy={busy !== null} onUndo={undo} />
      )}
    </section>
  );
}

function Preview({
  loaded,
  hidden,
  busy,
  onChoose,
  onLaunch,
  onAdjust,
  onLaunchAll,
  onApply,
}: {
  loaded: Loaded;
  hidden: boolean;
  busy: boolean;
  onChoose: (note: string, index: number, trade: string) => void;
  onLaunch: (key: string, launch: Launch) => void;
  onAdjust: (key: string, on: boolean) => void;
  onLaunchAll: () => void;
  onApply: () => void;
}) {
  const { preview, choices, launches, adjusts, files } = loaded;
  const trades = new Map(preview.trades.map((trade) => [trade.id, trade]));
  const chosen = assignments(preview, choices, launches, adjusts);
  const count = new Set(chosen.flatMap((item) => ("trade_id" in item ? [item.trade_id] : []))).size;
  const launched = chosen.filter((item) => "ticker" in item).length;
  const problem = launchProblem(launches, choices);
  const waiting = unhandled(launches, choices);
  const rights = preview.notes
    .flatMap((note) => note.lines)
    .filter((line) => line.reason === "rights").length;
  const several = files.length > 1;
  const name = (index: number) => files[index]?.name ?? `Arquivo ${index + 1}`;
  const lines = (note: NotePreview) => (
    <ul className="divide-line divide-y">
      {note.lines.map((line, index) => (
        <LineRow
          key={index}
          line={line}
          tradeDate={note.trade_date}
          note={note}
          options={line.trade_ids.flatMap((tradeId) => trades.get(tradeId) ?? [])}
          value={choices[lineKey(note.key, index)] ?? ""}
          taken={takenElsewhere(preview, choices, note.key, index)}
          launch={launches[lineKey(note.key, index)]}
          adjust={adjusts[lineKey(note.key, index)] ?? false}
          hidden={hidden}
          onChoose={(trade) => onChoose(note.key, index, trade)}
          onLaunch={(launch) => onLaunch(lineKey(note.key, index), launch)}
          onAdjust={(on) => onAdjust(lineKey(note.key, index), on)}
        />
      ))}
    </ul>
  );
  return (
    <div className="flex flex-col gap-4">
      {(several || preview.notes.length > 1) && <Summary loaded={loaded} />}
      {missingSummary(preview) && (
        <p role="status" className="bg-warn-bg text-warn-ink rounded-lg p-3 text-sm font-medium">
          {missingSummary(preview)}
        </p>
      )}
      {rights > 0 && (
        <p className="border-line rounded-xl border p-3 text-sm">
          {quantity(rights, "negócio é", "negócios são")} de direito ou recibo de subscrição, que a
          carteira ainda não guarda. As notas entram sem {rights === 1 ? "ele" : "eles"} e ficam
          marcadas como pendentes na lista abaixo.
        </p>
      )}
      {waiting > 0 && (
        <div className="border-line flex flex-wrap items-center gap-3 rounded-xl border p-3 text-sm">
          <p className="min-w-0 flex-1">
            {quantity(waiting, "negócio não está", "negócios não estão")} na carteira. Dá para
            lançar pela nota, com a data do pregão e as taxas. Se depois vier o Excel da B3, o mesmo
            negócio não entra duas vezes.
          </p>
          <button type="button" onClick={onLaunchAll} disabled={busy} className={ROW_ACTION}>
            Lançar todos pela nota
          </button>
        </div>
      )}
      <Problems preview={preview} name={name} several={several} />
      {preview.notes.map((note) => {
        const header = (
          <NoteHeader note={note} hidden={hidden} file={several ? name(note.file) : null} />
        );
        const fold = preview.notes.length >= COLLAPSE_FROM && !needsAttention(note);
        return (
          <article key={note.key} className="border-line flex flex-col gap-3 rounded-xl border p-4">
            {header}
            {fold ? (
              <details>
                <summary className="text-brand focus-visible:outline-brand cursor-pointer text-sm font-medium focus-visible:outline-2">
                  Tudo casado. Conferir {quantity(note.lines.length, "negócio")}
                </summary>
                <div className="mt-3">{lines(note)}</div>
              </details>
            ) : (
              lines(note)
            )}
          </article>
        );
      })}
      {problem && (
        <p role="alert" className="text-loss text-sm">
          {problem}
        </p>
      )}
      <button
        type="button"
        onClick={onApply}
        disabled={busy || count + launched === 0 || problem !== null}
        className={`${PRIMARY} self-start`}
      >
        {applyLabel(count, launched)}
      </button>
    </div>
  );
}

function Summary({ loaded }: { loaded: Loaded }) {
  const { preview } = loaded;
  const count = tally(preview);
  const read = preview.files.filter((file) => file.error === null).length;
  return (
    <p className="text-sm font-medium">
      {quantity(preview.notes.length, "nota")} em {read} de{" "}
      {quantity(preview.files.length, "arquivo")}:{" "}
      {quantity(count.matched, "negócio casado", "negócios casados")}, {count.ambiguous} para você
      escolher, {count.missing} {pick(count.missing, "não encontrado", "não encontrados")}.
    </p>
  );
}

/** Arquivos que não abriram e folhas que a leitura recusou. */
function Problems({
  preview,
  name,
  several,
}: {
  preview: NotesPreview;
  name: (index: number) => string;
  several: boolean;
}) {
  const unread = preview.files.flatMap((file, index) =>
    file.error ? [{ index, error: file.error, locked: file.code !== null }] : [],
  );
  if (unread.length === 0 && preview.errors.length === 0) return null;
  return (
    <ul className="bg-warn-bg text-warn-ink flex flex-col gap-1 rounded-xl p-3 text-sm break-words">
      {unread.map((item) => (
        <li key={`file-${item.index}`}>
          <span className="font-medium">{name(item.index)}:</span> {item.error}
        </li>
      ))}
      {unread.some((item) => item.locked) && (
        <li>Se esses arquivos usam outra senha, escolha só eles e leia de novo com a certa.</li>
      )}
      {preview.errors.map((item, index) => (
        <li key={index}>
          {several && <span className="font-medium">{name(item.file)}: </span>}
          {item.message}
        </li>
      ))}
    </ul>
  );
}

function NoteHeader({
  note,
  hidden,
  file,
}: {
  note: NotePreview;
  hidden: boolean;
  file: string | null;
}) {
  const irrf = withheldText(note, formatMoney(note.withheld, "BRL", hidden));
  return (
    <div className="text-sm">
      <h3 className="text-base font-semibold">Nota {note.number}</h3>
      {file && <p className="text-muted text-xs break-all">{file}</p>}
      <p className="text-muted">
        Pregão {formatDate(note.trade_date)}, liquidação {formatDate(note.settlement_date)}. Taxas:{" "}
        {formatMoney(note.costs, "BRL", hidden)}.{irrf && ` ${irrf}`}
      </p>
      {note.applied && (
        <p className="bg-warn-bg text-warn-ink mt-2 rounded-lg p-2">
          Esta nota já foi aplicada. Aplicar de novo substitui o que ela tinha gravado.
        </p>
      )}
    </div>
  );
}

function tradeLabel(trade: NoteTradeOption, hidden: boolean): string {
  const fees =
    Number(trade.fees) > 0 ? `, taxa atual ${formatMoney(trade.fees, "BRL", hidden)}` : "";
  return (
    `${trade.ticker} em ${formatDate(trade.trade_date)}: ` +
    `${formatQuantity(trade.quantity, hidden)} a ${formatMoney(trade.price, "BRL", hidden)}${fees}`
  );
}

function LineRow({
  line,
  note,
  tradeDate,
  options,
  value,
  taken,
  launch,
  adjust,
  hidden,
  onChoose,
  onLaunch,
  onAdjust,
}: {
  line: NoteLine;
  note: NotePreview;
  tradeDate: string;
  options: NoteTradeOption[];
  value: string;
  taken: Set<string>;
  launch: Launch | undefined;
  adjust: boolean;
  hidden: boolean;
  onChoose: (trade: string) => void;
  onLaunch: (launch: Launch) => void;
  onAdjust: (on: boolean) => void;
}) {
  const hintId = useId();
  const nearId = useId();
  const selected = options.find((trade) => trade.id === value);
  const side = line.side === "buy" ? "Compra" : "Venda";
  return (
    <li className="grid gap-2 py-3 text-sm first:pt-0 last:pb-0 sm:grid-cols-2 sm:gap-4">
      <div className="min-w-0">
        <p className="font-medium">
          {side} de {formatQuantity(line.quantity, hidden)} a{" "}
          {formatMoney(line.price, "BRL", hidden)}
        </p>
        <p className="text-muted break-words">{line.title}</p>
        <p>
          Taxas desta linha:{" "}
          <span className="font-semibold tabular-nums">{formatMoney(line.fee, "BRL", hidden)}</span>
        </p>
      </div>
      {line.status === "missing" ? (
        <div className="flex min-w-0 flex-col gap-2 self-start">
          <p className="bg-warn-bg text-warn-ink rounded-lg p-2">
            {missingText(line, note, hidden)}
          </p>
          {options.length > 0 && (
            <LinkControl
              line={line}
              side={side}
              options={options}
              value={value}
              taken={taken}
              adjust={adjust}
              hidden={hidden}
              onChoose={onChoose}
              onAdjust={onAdjust}
            />
          )}
          {launch && !value && (
            <LaunchControl line={line} side={side} launch={launch} onLaunch={onLaunch} />
          )}
        </div>
      ) : (
        <div className="flex min-w-0 flex-col gap-1.5">
          <label className={LABEL}>
            <span>
              {line.status === "ambiguous"
                ? "Mais de um lançamento possível: escolha"
                : "Lançamento"}
              {/* O leitor de tela precisa saber de qual linha é cada escolha. */}
              <span className="sr-only">
                {" "}
                ({side.toLowerCase()} de {line.title})
              </span>
            </span>
            <select
              value={value}
              onChange={(event) => onChoose(event.target.value)}
              aria-describedby={
                [selected?.is_settlement_date ? hintId : "", line.near ? nearId : ""]
                  .filter(Boolean)
                  .join(" ") || undefined
              }
              className={FIELD}
            >
              <option value="">Não aplicar</option>
              {options.map((trade) => (
                <option key={trade.id} value={trade.id} disabled={taken.has(trade.id)}>
                  {tradeLabel(trade, hidden)}
                </option>
              ))}
            </select>
          </label>
          {selected?.is_settlement_date && (
            <p id={hintId} className="text-muted text-xs">
              A data passa de {formatDate(selected.trade_date)} (liquidação) para{" "}
              {formatDate(tradeDate)} (pregão).
            </p>
          )}
          {line.near && (
            <p id={nearId} className="text-warn-ink text-xs">
              {NEAR_TEXT}
            </p>
          )}
        </div>
      )}
    </li>
  );
}

/** Linha com outra quantidade ou preço: ligar a um lançamento perto e, se a pessoa marcar,
 * corrigi-lo com os valores da nota. */
function LinkControl({
  line,
  side,
  options,
  value,
  taken,
  adjust,
  hidden,
  onChoose,
  onAdjust,
}: {
  line: NoteLine;
  side: string;
  options: NoteTradeOption[];
  value: string;
  taken: Set<string>;
  adjust: boolean;
  hidden: boolean;
  onChoose: (trade: string) => void;
  onAdjust: (on: boolean) => void;
}) {
  const changeId = useId();
  const what = `${side.toLowerCase()} de ${line.title}`;
  const selected = options.find((trade) => trade.id === value);
  const change = selected ? adjustText(line, selected, hidden) : null;
  const fixable = selected ? canAdjust(line, selected) : false;
  return (
    <div className="flex flex-col gap-1.5">
      <label className={LABEL}>
        <span>
          Ligar a um lançamento<span className="sr-only"> ({what})</span>
        </span>
        <select value={value} onChange={(event) => onChoose(event.target.value)} className={FIELD}>
          <option value="">Não ligar</option>
          {options.map((trade) => (
            <option key={trade.id} value={trade.id} disabled={taken.has(trade.id)}>
              {tradeLabel(trade, hidden)}
            </option>
          ))}
        </select>
      </label>
      {change && !fixable && (
        <p className="text-muted text-xs">
          Sem o código do ativo na nota, o lançamento só recebe as taxas. Se a quantidade ou o preço
          estiverem errados, corrija em Compras e vendas.
        </p>
      )}
      {change && fixable && (
        <>
          <label className="flex min-h-11 items-center gap-2 font-medium">
            <input
              type="checkbox"
              checked={adjust}
              onChange={(event) => onAdjust(event.target.checked)}
              aria-describedby={changeId}
              className="size-4"
            />
            Usar a quantidade e o preço da nota
            <span className="sr-only"> ({what})</span>
          </label>
          <p id={changeId} className="text-muted text-xs">
            {adjust ? change : "Sem marcar, o lançamento só recebe as taxas."}
          </p>
        </>
      )}
    </div>
  );
}

/** Linha sem lançamento: marcar para lançar pela nota e o código do ativo. */
function LaunchControl({
  line,
  side,
  launch,
  onLaunch,
}: {
  line: NoteLine;
  side: string;
  launch: Launch;
  onLaunch: (launch: Launch) => void;
}) {
  const id = useId();
  const what = `${side.toLowerCase()} de ${line.title}`;
  return (
    <div className="flex flex-wrap items-end gap-3">
      <label className="flex min-h-11 items-center gap-2 font-medium">
        <input
          type="checkbox"
          checked={launch.on}
          onChange={(event) => onLaunch({ ...launch, on: event.target.checked })}
          className="size-4"
        />
        Lançar pela nota
        <span className="sr-only"> ({what})</span>
      </label>
      <div className="flex flex-col gap-1">
        <label htmlFor={id} className="text-muted text-xs font-medium">
          Código do ativo<span className="sr-only"> ({what})</span>
        </label>
        <input
          id={id}
          value={launch.ticker}
          maxLength={12}
          autoCapitalize="characters"
          spellCheck={false}
          placeholder="ex.: PETR4"
          onChange={(event) =>
            onLaunch({
              on: launch.on || event.target.value.trim() !== "",
              ticker: event.target.value,
            })
          }
          className={`${FIELD} w-32 uppercase`}
        />
      </div>
      {!line.ticker && launch.ticker && line.suggested_ticker === launch.ticker && (
        <p className="text-muted w-full text-xs">
          Código sugerido pelo nome da empresa. Confira antes de lançar.
        </p>
      )}
    </div>
  );
}

function SavedNotes({
  notes,
  hidden,
  busy,
  onUndo,
}: {
  notes: SavedNote[];
  hidden: boolean;
  busy: boolean;
  onUndo: (note: SavedNote) => void;
}) {
  const [all, setAll] = useState(false);
  const pending = notes.filter((note) => note.left_out > 0);
  return (
    <div className="flex flex-col gap-2">
      {pending.length > 0 && (
        <section
          aria-labelledby="notes-pending"
          className="bg-warn-bg text-warn-ink flex flex-col gap-1 rounded-xl p-3 text-sm"
        >
          <h3 id="notes-pending" className="font-semibold">
            Pendências das notas ({pending.length})
          </h3>
          <ul className="flex flex-col gap-1">
            {pending.map((note) => (
              <li key={note.id}>
                <span className="font-medium">
                  Nota {note.number}, pregão {formatDate(note.trade_date)}:
                </span>{" "}
                {pendingText(note)}
              </li>
            ))}
          </ul>
        </section>
      )}
      <h3 className="text-sm font-semibold">Notas aplicadas ({notes.length})</h3>
      <ul className="divide-line border-line divide-y rounded-xl border">
        {(all ? notes : notes.slice(0, SAVED_SHOWN)).map((note) => (
          <li key={note.id} className="flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
            <span className="min-w-0 flex-1">
              <span className="block font-medium">
                Nota {note.number}, pregão {formatDate(note.trade_date)}
                {note.left_out > 0 && (
                  <span className="text-warn-ink">
                    {" "}
                    * {quantity(note.left_out, "negócio de fora", "negócios de fora")}
                  </span>
                )}
              </span>
              <span className="text-muted block text-xs">
                Taxas {formatMoney(note.costs, "BRL", hidden)} em{" "}
                {quantity(note.trades, "lançamento")}
              </span>
            </span>
            <button
              type="button"
              disabled={busy}
              onClick={() => onUndo(note)}
              aria-label={`Desfazer a nota ${note.number}`}
              className={ROW_ACTION}
            >
              Desfazer
            </button>
          </li>
        ))}
      </ul>
      {notes.length > SAVED_SHOWN && (
        <button
          type="button"
          onClick={() => setAll(!all)}
          aria-expanded={all}
          className="text-brand focus-visible:outline-brand self-start text-sm font-semibold hover:underline focus-visible:outline-2"
        >
          {all ? "Mostrar só as últimas" : `Mostrar todas (${notes.length})`}
        </button>
      )}
    </div>
  );
}
