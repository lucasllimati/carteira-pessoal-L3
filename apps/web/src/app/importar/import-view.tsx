"use client";

import { useConfirm } from "@/components/confirm-dialog";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { ImportIcon } from "@/components/icons";
import { usePortfolio } from "@/components/portfolio-provider";
import { missingBuyHref, missingBuyTicker } from "@/lib/missing-buy";
import type { ImportCountKind, ImportResult, ImportSummary } from "@/lib/api";
import { TEMPLATE_URL } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { count, pick } from "@/lib/plural";
import { dropHeldFile, heldFile, prepareSharing } from "@/lib/shared-file";

import { SheetDownload } from "@/components/sheet-download";

import { FolderCard } from "./folder-card";
import { NoteImport } from "./note-import";
import { SheetReview } from "./sheet-review";
import {
  BTN_LINK,
  BTN_PRIMARY,
  BTN_SECONDARY,
  FIELD_BASE,
  LABEL,
  ROW_ACTION,
} from "@/components/ui";

const SOURCE_LABEL = {
  template_csv: "modelo CSV",
  b3_negociacao: "Negociação da B3",
  b3_movimentacao: "Movimentação da B3 (extrato)",
} as const;

const COUNT_LABEL: Record<ImportCountKind, string> = {
  trades: "compras e vendas",
  events: "eventos",
  income: "proventos",
  fixed_income: "renda fixa",
  rights: "direitos e recibos de subscrição",
};

const dateTime = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

export function ImportView() {
  const {
    status,
    quotes,
    setQuotes,
    importFile,
    lastImport,
    imports,
    undoImport,
    offline,
    activePortfolio,
    portfolios,
  } = usePortfolio();
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  // O último arquivo enviado fica só na memória desta tela: é ele que traz as linhas de volta.
  // Trocar de carteira limpa o `lastImport`, e o botão some junto.
  // Vai com a data usada no envio: trazer de volta não alcança o que ficou de fora.
  const [sent, setSent] = useState<{ file: File; since: string } | null>(null);
  const [since, setSince] = useState("");
  // A planilha da carteira editada: abre a conferência do antes e depois. Trocar de
  // carteira compara de novo, com a nova.
  const [sheet, setSheet] = useState<File | null>(null);
  // Veio do "Compartilhar" do celular: espera aqui, para dar tempo de escolher a data.
  const [note, setNote] = useState<File | null>(null);
  const [received, setReceived] = useState(() => heldFile("investimentos"));
  useEffect(() => {
    dropHeldFile();
    void prepareSharing();
  }, []);

  function handle(file: File | undefined) {
    if (!file || offline) return;
    setSent({ file, since });
    setSheet(null);
    setReceived(null);
    void importFile(file, false, since).then((kind) => {
      if (kind === "sheet") setSheet(file);
    });
    if (inputRef.current) inputRef.current.value = "";
  }

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="flex flex-col gap-5">
        <div>
          <h1 className="sr-only">Importar lançamentos</h1>
          <p className="text-muted max-w-prose">
            Os lançamentos ficam salvos na sua conta. Enviar o mesmo arquivo de novo não duplica
            nada, e um período sobreposto só acrescenta o que é novo.
          </p>
          {activePortfolio && portfolios.length > 1 && (
            <p
              className={`mt-3 max-w-prose rounded-xl p-3 text-sm ${
                activePortfolio.is_main ? "bg-mist" : "bg-warn-bg text-warn-ink"
              }`}
            >
              Importando para: <strong>{activePortfolio.name}</strong>
              {activePortfolio.is_main
                ? " (a carteira principal, a do imposto de renda)."
                : ". Esta não é a carteira principal: o que entrar aqui não conta no imposto de renda."}
            </p>
          )}
        </div>

        {offline && (
          <p className="bg-warn-bg text-warn-ink rounded-xl p-4 text-sm">
            Importar está indisponível enquanto o servidor estiver fora do ar.
          </p>
        )}

        {/* No celular o passo a passo fica no fim da página: o atalho leva até ele. */}
        <p className="flex flex-wrap items-center gap-x-5 text-sm lg:hidden">
          <a href="#como-obter" className={BTN_LINK}>
            Como baixar o arquivo da B3
          </a>
          <Link href="/lancamentos?novo=1" className={BTN_LINK}>
            Lançar à mão, sem arquivo
          </Link>
        </p>

        <div className="bg-surface flex flex-wrap items-end gap-x-4 gap-y-3 rounded-2xl p-4 text-sm">
          <label className={LABEL}>
            Importar só a partir de (opcional)
            <input
              type="date"
              value={since}
              disabled={offline}
              onChange={(event) => setSince(event.target.value)}
              aria-describedby="ajuda-data"
              className={FIELD_BASE}
            />
          </label>
          {since && (
            <button type="button" onClick={() => setSince("")} className={BTN_SECONDARY}>
              Importar tudo
            </button>
          )}
          <p id="ajuda-data" className="text-muted w-full max-w-prose">
            {since
              ? `O que o arquivo tem de antes de ${formatDate(since)} fica de fora, e o que já está salvo dessa época não muda. Escolha a data antes do arquivo.`
              : "Em branco, entra o arquivo inteiro. Escolha a data antes do arquivo."}{" "}
            Não vale para a planilha da carteira.
          </p>
        </div>

        {received && (
          <div className="bg-mist flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4 text-sm">
            <p className="min-w-0 break-words">
              Recebido: <strong>{received.name}</strong>
            </p>
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                disabled={offline}
                onClick={() => handle(received)}
                className={BTN_PRIMARY}
              >
                Importar este arquivo
              </button>
              <button type="button" onClick={() => setReceived(null)} className={BTN_SECONDARY}>
                Descartar
              </button>
            </div>
          </div>
        )}

        <FolderCard onImport={handle} onNote={setNote} />

        <label
          aria-disabled={offline}
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            handle(event.dataTransfer.files[0]);
          }}
          className={`focus-within:outline-brand flex cursor-pointer flex-col items-center gap-3 rounded-2xl border-2 border-dashed px-6 py-14 text-center focus-within:outline-2 ${
            dragging ? "border-brand bg-mist" : "border-line bg-surface hover:border-brand/60"
          }`}
        >
          <span className="bg-mist text-brand grid size-12 place-items-center rounded-full">
            <ImportIcon className="size-6" />
          </span>
          <span className="text-base font-semibold">
            <span className="pointer-coarse:hidden">Arraste o arquivo ou clique para escolher</span>
            <span className="hidden pointer-coarse:inline">Toque para escolher o arquivo</span>
          </span>
          <span className="text-muted text-sm">
            Excel da B3 (Negociação ou Movimentação), modelo CSV ou a planilha da carteira, até 2 MB
          </span>
          <input
            ref={inputRef}
            type="file"
            accept=".csv,.txt,.xlsx"
            className="sr-only"
            disabled={offline}
            onChange={(event) => handle(event.target.files?.[0])}
          />
        </label>

        <label className="bg-surface flex items-start gap-3 rounded-2xl p-4 text-sm">
          <input
            type="checkbox"
            checked={quotes}
            disabled={offline}
            onChange={(event) => setQuotes(event.target.checked)}
            className="mt-0.5 size-4 accent-[var(--brand)]"
          />
          <span>
            <span className="font-semibold">Buscar cotações atuais</span>
            <span className="text-muted mt-0.5 block">
              Mostra valor de mercado e rentabilidade. Envia ao Yahoo Finance (e, para completar o
              cadastro dos ativos, ao site da B3) apenas os códigos dos ativos, sem quantidades nem
              valores.
            </span>
          </span>
        </label>

        <div aria-live="polite">
          {status.kind === "loading" && (
            <p className="text-muted animate-pulse text-sm">{status.message}</p>
          )}
          {status.kind === "error" && (
            <div role="alert" className="border-loss/40 bg-surface rounded-2xl border p-4 text-sm">
              <p className="text-loss font-semibold">Não foi possível concluir.</p>
              <p className="mt-1">{status.message}</p>
              <MissingBuyAction message={status.message} />
              {sent?.since && missingBuyTicker(status.message) !== null && (
                <p className="mt-2">
                  Você importou só a partir de {formatDate(sent.since)}: a compra que falta pode ser
                  de antes dessa data.
                </p>
              )}
            </div>
          )}
          {status.kind === "idle" && lastImport && (
            <LastImport
              result={lastImport}
              onRestore={
                sent && !offline ? () => void importFile(sent.file, true, sent.since) : undefined
              }
            />
          )}
        </div>

        {sheet && (
          <SheetReview
            key={`planilha-${activePortfolio?.id ?? "principal"}`}
            file={sheet}
            onClose={() => setSheet(null)}
          />
        )}

        <ImportHistory imports={imports} onUndo={(id) => void undoImport(id)} />

        {/* A chave recomeça a seção ao trocar de carteira: prévia e notas são de uma só. */}
        <NoteImport
          key={`${activePortfolio?.id ?? "principal"}-${note?.name ?? ""}-${note?.lastModified ?? ""}`}
          incoming={note}
        />
      </div>

      <aside aria-label="Como obter os arquivos" className="flex flex-col gap-4 text-sm">
        <section className="bg-surface rounded-2xl p-5 sm:p-6">
          <h2 className="font-display text-lg font-semibold">Editar na planilha</h2>
          <ol className="text-muted mt-2 mb-4 list-decimal space-y-1.5 pl-5">
            <li>
              Baixe a carteira. O Excel tem duas abas, Compras e vendas e Proventos; o CSV leva só a
              primeira.
            </li>
            <li>
              Mude o que quiser. Para incluir um lançamento, crie uma linha com a coluna{" "}
              <strong className="text-ink">id</strong> vazia; nas outras, não mexa no id.
            </li>
            <li>
              Envie o arquivo aqui. O app mostra o antes e o depois e só grava se você confirmar.
            </li>
          </ol>
          <SheetDownload />
          <p className="text-muted mt-3">
            No provento por cota, mude o valor por cota: a quantidade e o total vêm da posição na
            data com. Proventos estimados, eventos e renda fixa não vão nessa planilha.
          </p>
        </section>
        <section id="como-obter" className="bg-surface scroll-mt-20 rounded-2xl p-5 sm:p-6">
          <h2 className="font-display text-lg font-semibold">Excel da B3</h2>
          <ol className="text-muted mt-2 list-decimal space-y-1.5 pl-5">
            <li>
              Entre na{" "}
              <a
                href="https://www.investidor.b3.com.br"
                target="_blank"
                rel="noopener noreferrer"
                className="text-brand font-medium underline underline-offset-2"
              >
                Área do Investidor da B3
                <span className="sr-only"> (abre em outra aba)</span>
              </a>{" "}
              com o seu CPF.
            </li>
            <li>
              Abra Extratos e depois <strong className="text-ink">Movimentação</strong>. Ela traz
              tudo: compras, vendas, proventos, renda fixa e eventos como desdobramento (uma ação
              vira várias) e bonificação (ações que a empresa dá). A outra opção,{" "}
              <strong className="text-ink">Negociação</strong>, traz só compras e vendas.
            </li>
            <li>Escolha o período desde a sua primeira compra.</li>
            <li>Baixe em Excel e envie aqui. O app reconhece qual dos dois é.</li>
          </ol>
          <p className="text-muted mt-3">
            Pode enviar os dois: a mesma compra não entra duas vezes. A B3 não informa a taxa da
            corretora (corretagem) nem quanto custaram as ações de bonificação e subscrição (direito
            de comprar ações novas); o app avisa o que falta.
          </p>
        </section>
        <section className="bg-surface rounded-2xl p-5 sm:p-6">
          <h2 className="font-display text-lg font-semibold">Modelo CSV</h2>
          <p className="text-muted mt-2">
            Para incluir corretagem, ativos do exterior (Nomad) ou ajustes. Uma linha por compra ou
            venda.
          </p>
          <a
            href={TEMPLATE_URL}
            className="text-brand mt-3 inline-block font-medium underline underline-offset-2"
          >
            Baixar modelo CSV
          </a>
        </section>
      </aside>
    </div>
  );
}

export function LastImport({
  result,
  onRestore,
}: {
  result: ImportResult;
  onRestore?: () => void;
}) {
  const rejected = result.rejected;
  const lineErrors = result.errors;
  const statement = result.kind === "statement";
  return (
    <div className="flex flex-col gap-3">
      <div className="bg-mist flex flex-col gap-3 rounded-xl p-4 text-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p>
            {result.already_imported ? (
              <>
                <span className="font-semibold">Este arquivo já tinha sido importado.</span>{" "}
                {result.notes.length > 0 ? "Nenhum item novo." : "Nada mudou."}
              </>
            ) : (
              <>
                <span className="font-semibold">
                  {count(result.inserted, "item novo salvo", "itens novos salvos")}
                </span>{" "}
                de {result.file_name}
                {result.duplicates > 0 && ` (${result.duplicates} já estavam na carteira)`}.
              </>
            )}
          </p>
          <Link href="/" className={BTN_PRIMARY}>
            Ver visão geral
          </Link>
        </div>
        {statement && !result.already_imported && (
          <ul className="flex flex-wrap gap-2" aria-label="O que entrou, por tipo">
            {result.breakdown
              .filter((item) => item.read > 0)
              .map((item) => (
                <li key={item.kind} className="bg-surface rounded-full px-3 py-1">
                  <span className="font-semibold tabular-nums">{item.inserted}</span>{" "}
                  {COUNT_LABEL[item.kind]}
                  {item.inserted < item.read && <span className="text-muted"> de {item.read}</span>}
                </li>
              ))}
          </ul>
        )}
      </div>
      {result.since && result.older > 0 && (
        <OlderLines amount={result.older} since={result.since} repeated={result.already_imported} />
      )}
      {result.excluded > 0 && <ExcludedLines amount={result.excluded} onRestore={onRestore} />}
      {result.notes.length > 0 && (
        <ul className="bg-surface flex flex-col gap-2 rounded-xl p-4 text-sm">
          {result.notes.map((note) => (
            <li key={note} className="flex gap-2">
              <span aria-hidden className="bg-accent mt-1.5 size-2 shrink-0 rounded-full" />
              <span>{note}</span>
            </li>
          ))}
        </ul>
      )}
      {rejected.length > 0 && (
        <details className="bg-warn-bg text-warn-ink rounded-xl p-4 text-sm" open>
          <summary className="cursor-pointer font-semibold">
            {count(rejected.length, "lançamento não entrou", "lançamentos não entraram")}
          </summary>
          <p className="mt-2">
            O extrato costuma começar no meio do histórico: uma venda sem a compra anterior (de
            outra corretora ou de antes do período) não fecha. Lance a compra que falta pelo botão
            de cada linha, desfaça esta importação (em &quot;Importações salvas&quot;, abaixo) e
            envie de novo.
          </p>
          <LineList errors={rejected} withAction />
        </details>
      )}
      {lineErrors.length > 0 && (
        <details className="bg-warn-bg text-warn-ink rounded-xl p-4 text-sm" open>
          <summary className="cursor-pointer font-semibold">
            {count(lineErrors.length, "linha com problema", "linhas com problema")}
          </summary>
          <LineList errors={lineErrors} />
        </details>
      )}
      {result.skipped.length > 0 && (
        <details className="bg-surface rounded-xl p-4 text-sm">
          <summary className="cursor-pointer font-semibold">
            {count(
              result.skipped.reduce((total, item) => total + item.count, 0),
              "linha ignorada",
              "linhas ignoradas",
            )}{" "}
            de propósito
          </summary>
          <p className="text-muted mt-2">
            Não mudam a carteira: empréstimo de ações, transferências entre corretoras, direitos de
            subscrição e linhas só informativas. O aluguel você acompanha enviando as notas em{" "}
            <Link href="/aluguel" className="text-ink font-medium underline underline-offset-4">
              Aluguel de ações
            </Link>
            .
          </p>
          <ul className="mt-2 space-y-1">
            {result.skipped.map((item) => (
              <li key={item.label} className="flex justify-between gap-3">
                <span>{item.label}</span>
                <span className="tabular-nums">{item.count}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

/** O que o arquivo tem de antes da data escolhida. Num arquivo repetido pode já estar salvo. */
function OlderLines({
  amount,
  since,
  repeated,
}: {
  amount: number;
  since: string;
  repeated: boolean;
}) {
  return (
    <p className="bg-surface max-w-prose rounded-xl p-4 text-sm">
      {repeated ? (
        <>
          O arquivo tem {count(amount, "linha", "linhas")} de antes de {formatDate(since)}, que não{" "}
          {pick(amount, "foi conferida", "foram conferidas")} desta vez.
        </>
      ) : (
        <>
          <span className="font-semibold">
            {count(amount, "linha ficou de fora", "linhas ficaram de fora")}
          </span>{" "}
          por {pick(amount, "ser", "serem")} de antes de {formatDate(since)}. Para incluir, limpe a
          data e envie o arquivo de novo: o que já entrou não duplica.
        </>
      )}
    </p>
  );
}

/** Linha excluída não volta sozinha ao reenviar o arquivo: quem decide é a pessoa. */
function ExcludedLines({ amount, onRestore }: { amount: number; onRestore?: () => void }) {
  return (
    <div className="bg-surface flex flex-wrap items-center justify-between gap-3 rounded-xl p-4 text-sm">
      <p className="max-w-prose">
        <span className="font-semibold">
          {count(
            amount,
            "linha que você excluiu continua de fora",
            "linhas que você excluiu continuam de fora",
          )}
          .
        </span>{" "}
        {onRestore
          ? "Trazer de volta recoloca na carteira todas as linhas deste arquivo que você tinha excluído."
          : "Para trazer de volta, envie o arquivo de novo."}
      </p>
      {onRestore && (
        <button type="button" onClick={onRestore} className={BTN_SECONDARY}>
          Trazer de volta
        </button>
      )}
    </div>
  );
}

function LineList({
  errors,
  withAction = false,
}: {
  errors: ImportResult["errors"];
  withAction?: boolean;
}) {
  return (
    <ul className="mt-2 space-y-2">
      {errors.map((error, index) => (
        <li key={index} className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span>
            {error.line > 0 ? `Linha ${error.line}: ` : ""}
            {error.message}
          </span>
          {withAction && <MissingBuyAction message={error.message} />}
        </li>
      ))}
    </ul>
  );
}

/** "Lançar a compra de X" quando a recusa é de venda ou evento sem a compra anterior. */
function MissingBuyAction({ message }: { message: string }) {
  const ticker = missingBuyTicker(message);
  if (ticker === null) return null;
  return (
    <Link
      href={missingBuyHref(ticker)}
      className="font-semibold whitespace-nowrap underline underline-offset-4"
    >
      Lançar a compra de {ticker}
    </Link>
  );
}

function ImportHistory({
  imports,
  onUndo,
}: {
  imports: ImportSummary[];
  onUndo: (id: string) => void;
}) {
  const ask = useConfirm();
  if (imports.length === 0) return null;
  return (
    <section aria-labelledby="historico" className="flex flex-col gap-3">
      <h2 id="historico" className="font-display text-lg font-semibold">
        Importações salvas
      </h2>
      <ul className="divide-line bg-surface divide-y overflow-hidden rounded-2xl">
        {[...imports].reverse().map((item) => (
          <li key={item.id} className="flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
            <span className="min-w-0 flex-1">
              <span className="block truncate font-medium">{item.file_name}</span>
              <span className="text-muted text-xs">
                {SOURCE_LABEL[item.source]}, {dateTime.format(new Date(item.created_at))},{" "}
                {item.trades_inserted} de {item.trades_read}{" "}
                {item.source === "b3_movimentacao"
                  ? pick(item.trades_inserted, "item novo", "itens novos")
                  : pick(item.trades_inserted, "lançamento novo", "lançamentos novos")}
              </span>
            </span>
            <button
              type="button"
              onClick={() => {
                void ask(
                  `Desfazer a importação de ${item.file_name}? Sai da carteira tudo o que este ` +
                    "arquivo trouxe, inclusive as linhas que você corrigiu; as que você excluiu " +
                    "continuam de fora (ao enviar de novo, dá para trazer de volta). " +
                    "Ativos que saírem perdem o preço teto e as metas. " +
                    "Se outro arquivo cobria o mesmo período, desfaça e importe ele de novo também.",
                  { confirmLabel: "Desfazer", title: "Desfazer importação" },
                ).then((yes) => {
                  if (yes) onUndo(item.id);
                });
              }}
              className={ROW_ACTION}
            >
              Desfazer
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
