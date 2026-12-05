"use client";

import { useId, useState } from "react";

import { LoadError } from "@/components/load-error";
import { PasswordInput } from "@/components/password-input";
import { usePortfolio } from "@/components/portfolio-provider";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { NoteLine, NotePreview, NotesPreview, NoteTradeOption, SavedNote } from "@/lib/api";
import {
  assignments,
  choose,
  defaultChoices,
  lineKey,
  takenElsewhere,
  type Choices,
} from "@/lib/brokerage";
import { formatDate, formatMoney, formatQuantity } from "@/lib/format";

type Loaded = { file: File; preview: NotesPreview; choices: Choices };

function appliedMessage(done: api.NotesApplied): string {
  const dates = done.dates_kept
    ? " As datas ficaram como estavam, porque o pregão deixaria uma venda antes da compra. " +
      "Importar o Excel de Negociação da B3 acerta todas."
    : done.redated > 0
      ? ` ${done.redated} passaram da data de liquidação para a do pregão.`
      : "";
  return `Taxas gravadas em ${done.trades} lançamento(s).${dates}`;
}

function undoneMessage(done: api.NoteUndone): string {
  const kept = done.kept > 0 ? ` ${done.kept} ficaram como você corrigiu.` : "";
  return `Nota desfeita: ${done.restored} lançamento(s) voltaram ao que eram.${kept}`;
}

export function NoteImport() {
  const { offline, hidden, refresh } = usePortfolio();
  const [file, setFile] = useState<File | null>(null);
  const [formVersion, setFormVersion] = useState(0);
  const [password, setPassword] = useState("");
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const saved = useResource(api.listNotes);
  const id = useId();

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
    if (!file) return;
    void run("Lendo a nota…", async () => {
      setLoaded(null);
      const preview = await api.previewNotes(file, password);
      setLoaded({ file, preview, choices: defaultChoices(preview) });
    });
  }

  function apply() {
    if (!loaded) return;
    const chosen = assignments(loaded.preview, loaded.choices);
    void run("Gravando as taxas…", async () => {
      const done = await api.applyNotes(loaded.file, password, chosen);
      setLoaded(null);
      setFile(null);
      setPassword("");
      setFormVersion((version) => version + 1);
      setMessage(appliedMessage(done));
      await Promise.all([refresh(), saved.reload()]);
    });
  }

  function undo(note: SavedNote) {
    const question =
      `Desfazer a nota ${note.number}? As taxas e as datas voltam ao que eram. ` +
      "O que você corrigiu depois fica como está.";
    if (!window.confirm(question)) return;
    void run("Desfazendo a nota…", async () => {
      const done = await api.undoNote(note.id);
      setLoaded(null);
      setMessage(undoneMessage(done));
      await Promise.all([refresh(), saved.reload()]);
    });
  }

  return (
    <section
      aria-labelledby={`${id}-title`}
      className="bg-surface flex flex-col gap-4 rounded-2xl p-5"
    >
      <div>
        <h2 id={`${id}-title`} className="font-semibold">
          Nota de corretagem (PDF)
        </h2>
        <p className="text-muted mt-1 max-w-prose text-sm">
          Coloca as taxas da nota nas compras e vendas que já estão na carteira, o que acerta o
          preço médio. Importe antes o Excel da B3 do mesmo período. O PDF não é guardado.
        </p>
      </div>
      <form onSubmit={read} className="grid items-start gap-3 sm:grid-cols-2">
        <label className={LABEL}>
          Arquivo da nota
          <input
            key={formVersion}
            type="file"
            accept="application/pdf,.pdf"
            disabled={offline}
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null);
              setLoaded(null);
              setError(null);
              setMessage(null);
            }}
            className={FIELD}
          />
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
            Só serve para abrir o arquivo e não é guardada.
          </span>
        </div>
        <button
          type="submit"
          className={`${PRIMARY} justify-self-start`}
          disabled={!file || offline || busy !== null}
        >
          Ler nota
        </button>
      </form>
      {/* Fica sempre na árvore (o leitor de tela precisa dela antes do aviso); vazia, anula o vão. */}
      <div aria-live="polite" className="flex flex-col gap-2 text-sm empty:-mt-4">
        {busy && <p className="text-muted animate-pulse">{busy}</p>}
        {error && (
          <p role="alert" className="border-loss/40 text-loss rounded-xl border p-3">
            {error}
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
  onApply,
}: {
  loaded: Loaded;
  hidden: boolean;
  busy: boolean;
  onChoose: (note: string, index: number, trade: string) => void;
  onApply: () => void;
}) {
  const { preview, choices } = loaded;
  const trades = new Map(preview.trades.map((trade) => [trade.id, trade]));
  const count = new Set(assignments(preview, choices).map((item) => item.trade_id)).size;
  return (
    <div className="flex flex-col gap-4">
      {preview.notes.map((note) => (
        <article key={note.key} className="border-line flex flex-col gap-3 rounded-xl border p-4">
          <NoteHeader note={note} hidden={hidden} />
          <ul className="divide-line divide-y">
            {note.lines.map((line, index) => (
              <LineRow
                key={index}
                line={line}
                tradeDate={note.trade_date}
                options={line.trade_ids.flatMap((tradeId) => trades.get(tradeId) ?? [])}
                value={choices[lineKey(note.key, index)] ?? ""}
                taken={takenElsewhere(preview, choices, note.key, index)}
                hidden={hidden}
                onChoose={(trade) => onChoose(note.key, index, trade)}
              />
            ))}
          </ul>
        </article>
      ))}
      {preview.errors.length > 0 && (
        <ul className="bg-warn-bg text-warn-ink flex flex-col gap-1 rounded-xl p-3 text-sm">
          {preview.errors.map((item, index) => (
            <li key={index}>{item.message}</li>
          ))}
        </ul>
      )}
      <button
        type="button"
        onClick={onApply}
        disabled={busy || count === 0}
        className={`${PRIMARY} self-start`}
      >
        {count === 0 ? "Nada para aplicar" : `Aplicar taxas em ${count} lançamento(s)`}
      </button>
    </div>
  );
}

function NoteHeader({ note, hidden }: { note: NotePreview; hidden: boolean }) {
  return (
    <div className="text-sm">
      <h3 className="text-base font-semibold">Nota {note.number}</h3>
      <p className="text-muted">
        Pregão {formatDate(note.trade_date)}, liquidação {formatDate(note.settlement_date)}. Taxas:{" "}
        {formatMoney(note.costs, "BRL", hidden)}.
        {note.withheld !== "0.00" &&
          ` IRRF retido: ${formatMoney(note.withheld, "BRL", hidden)} (imposto adiantado, não entra no preço médio).`}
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
  tradeDate,
  options,
  value,
  taken,
  hidden,
  onChoose,
}: {
  line: NoteLine;
  tradeDate: string;
  options: NoteTradeOption[];
  value: string;
  taken: Set<string>;
  hidden: boolean;
  onChoose: (trade: string) => void;
}) {
  const hintId = useId();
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
        <p className="bg-warn-bg text-warn-ink self-start rounded-lg p-2">
          Não achei este negócio na carteira. Importe o Excel da B3 desse período e leia a nota de
          novo.
        </p>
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
              aria-describedby={selected?.is_settlement_date ? hintId : undefined}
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
        </div>
      )}
    </li>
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
  return (
    <div className="flex flex-col gap-2">
      <h3 className="text-sm font-semibold">Notas aplicadas</h3>
      <ul className="divide-line border-line divide-y rounded-xl border">
        {notes.map((note) => (
          <li key={note.id} className="flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
            <span className="min-w-0 flex-1">
              <span className="block font-medium">
                Nota {note.number}, pregão {formatDate(note.trade_date)}
              </span>
              <span className="text-muted block text-xs">
                Taxas {formatMoney(note.costs, "BRL", hidden)} em {note.trades} lançamento(s)
              </span>
            </span>
            <button
              type="button"
              disabled={busy}
              onClick={() => onUndo(note)}
              aria-label={`Desfazer a nota ${note.number}`}
              className="border-line hover:bg-mist focus-visible:outline-brand rounded-full border px-3 py-1.5 font-medium focus-visible:outline-2 disabled:opacity-60"
            >
              Desfazer
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
