"use client";

import Link from "next/link";
import { useRef, useState } from "react";

import { ImportIcon } from "@/components/icons";
import { usePortfolio } from "@/components/portfolio-provider";
import { TEMPLATE_URL } from "@/lib/api";

const SOURCE_LABEL = {
  template_csv: "modelo CSV",
  b3_negociacao: "Excel de Negociação da B3",
} as const;

export function ImportView() {
  const { status, quotes, setQuotes, importFile } = usePortfolio();
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  function handle(file: File | undefined) {
    if (!file) return;
    void importFile(file);
    if (inputRef.current) inputRef.current.value = "";
  }

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="flex flex-col gap-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Importar lançamentos</h1>
          <p className="text-muted mt-1">
            Cada envio recalcula a carteira. Os dados ficam só nesta aba até a próxima etapa, quando
            a carteira passa a ser salva.
          </p>
        </div>

        <label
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
          className={`focus-within:outline-petrol flex cursor-pointer flex-col items-center gap-3 rounded-2xl border-2 border-dashed px-6 py-14 text-center focus-within:outline-2 ${
            dragging ? "border-petrol bg-mist" : "border-line bg-surface hover:border-petrol/60"
          }`}
        >
          <span className="bg-mist text-petrol grid size-12 place-items-center rounded-full">
            <ImportIcon className="size-6" />
          </span>
          <span className="text-base font-semibold">Arraste o arquivo ou clique para escolher</span>
          <span className="text-muted text-sm">
            Excel de Negociação da B3 (.xlsx) ou modelo CSV, até 2 MB
          </span>
          <input
            ref={inputRef}
            type="file"
            accept=".csv,.txt,.xlsx"
            className="sr-only"
            onChange={(event) => handle(event.target.files?.[0])}
          />
        </label>

        <label className="border-line bg-surface flex items-start gap-3 rounded-xl border p-4 text-sm">
          <input
            type="checkbox"
            checked={quotes}
            onChange={(event) => setQuotes(event.target.checked)}
            className="mt-0.5 size-4 accent-[var(--petrol)]"
          />
          <span>
            <span className="font-semibold">Buscar cotações atuais</span>
            <span className="text-muted mt-0.5 block">
              Mostra valor de mercado e rentabilidade. Envia ao Yahoo Finance apenas os códigos dos
              ativos, sem quantidades nem valores.
            </span>
          </span>
        </label>

        <div aria-live="polite">
          {status.kind === "loading" && (
            <p className="text-muted animate-pulse text-sm">
              Calculando {status.fileName}
              {quotes ? " e buscando cotações" : ""}…
            </p>
          )}
          {status.kind === "error" && (
            <div role="alert" className="border-loss/40 bg-surface rounded-xl border p-4 text-sm">
              <p className="text-loss font-semibold">Não foi possível calcular a carteira.</p>
              <p className="mt-1">{status.message}</p>
            </div>
          )}
          {status.kind === "ready" && (
            <div className="flex flex-col gap-3">
              <div className="bg-mist flex flex-wrap items-center justify-between gap-3 rounded-xl p-4 text-sm">
                <p>
                  <span className="font-semibold">{status.data.trades_read} lançamentos</span> lidos
                  de {status.fileName} ({SOURCE_LABEL[status.data.source]}).
                </p>
                <Link
                  href="/"
                  className="bg-petrol text-on-petrol hover:bg-petrol-strong rounded-lg px-4 py-2 font-medium"
                >
                  Ver visão geral
                </Link>
              </div>
              {status.data.errors.length > 0 && (
                <details className="bg-warn-bg text-warn-ink rounded-xl p-4 text-sm" open>
                  <summary className="cursor-pointer font-semibold">
                    {status.data.errors.length} linha(s) ignorada(s); o restante foi calculado
                  </summary>
                  <ul className="mt-2 space-y-1">
                    {status.data.errors.map((error) => (
                      <li key={`${error.line}-${error.message}`}>
                        {error.line > 0 ? `Linha ${error.line}: ` : ""}
                        {error.message}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </div>
          )}
        </div>
      </div>

      <aside className="flex flex-col gap-4 text-sm">
        <section className="border-line bg-surface rounded-xl border p-5">
          <h2 className="font-semibold">Excel da B3</h2>
          <ol className="text-muted mt-2 list-decimal space-y-1.5 pl-5">
            <li>Entre em investidor.b3.com.br.</li>
            <li>Abra Extratos e depois Negociação.</li>
            <li>Escolha o período desde a sua primeira compra.</li>
            <li>Baixe em Excel e envie aqui.</li>
          </ol>
          <p className="text-muted mt-3">A B3 não informa corretagem.</p>
        </section>
        <section className="border-line bg-surface rounded-xl border p-5">
          <h2 className="font-semibold">Modelo CSV</h2>
          <p className="text-muted mt-2">
            Para incluir corretagem, ativos do exterior (Nomad) ou ajustes. Uma linha por compra ou
            venda.
          </p>
          <a
            href={TEMPLATE_URL}
            className="text-petrol mt-3 inline-block font-medium underline underline-offset-2"
          >
            Baixar modelo CSV
          </a>
        </section>
      </aside>
    </div>
  );
}
