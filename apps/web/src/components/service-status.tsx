"use client";

import { useState } from "react";

import { usePortfolio } from "./portfolio-provider";

function RetryButton({ className = "" }: { className?: string }) {
  const { retry } = usePortfolio();
  const [busy, setBusy] = useState(false);
  return (
    <button
      type="button"
      disabled={busy}
      onClick={async () => {
        setBusy(true);
        try {
          await retry();
        } finally {
          setBusy(false);
        }
      }}
      className={`bg-brand text-on-brand hover:bg-brand-strong focus-visible:outline-brand rounded-full px-4 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60 ${className}`}
    >
      {busy ? "Verificando…" : "Tentar de novo"}
    </button>
  );
}

/** Tela inteira: não deu para verificar a sessão porque o servidor não respondeu. */
export function UnavailableScreen() {
  return (
    <main className="bg-bg grid min-h-screen place-items-center px-4 py-10">
      <section className="w-full max-w-md" aria-live="polite">
        <h1 className="font-display text-2xl font-semibold sm:text-3xl">
          Servidor indisponível no momento
        </h1>
        <p className="text-muted mt-2">
          A carteira não conseguiu falar com o servidor. Seus dados continuam salvos; assim que ele
          voltar, a tela atualiza sozinha.
        </p>
        <RetryButton className="mt-6" />
        {/* Os comandos só servem para quem roda o projeto: em produção (a família, pelo
            túnel), a tela diz só o que fazer. */}
        {process.env.NODE_ENV === "production" ? (
          <p className="text-muted mt-6 text-sm">
            Se continuar assim por muito tempo, avise quem instalou e cuida do app.
          </p>
        ) : (
          <details className="bg-surface mt-8 rounded-2xl p-4 text-sm">
            <summary className="cursor-pointer font-medium">
              Está rodando no seu computador?
            </summary>
            <ol className="text-muted mt-3 list-decimal space-y-1.5 pl-5">
              <li>Abra o Docker Desktop e espere “Engine running”.</li>
              <li>
                Num terminal, na pasta do projeto:{" "}
                <code className="bg-mist rounded px-1">docker compose up -d db</code>
              </li>
              <li>
                Em outro terminal:{" "}
                <code className="bg-mist rounded px-1">
                  uv run uvicorn carteira.api.main:app --reload
                </code>
              </li>
            </ol>
          </details>
        )}
      </section>
    </main>
  );
}

/** Faixa no topo quando a conexão cai com o usuário já logado: mantém os últimos dados. */
export function OfflineBanner() {
  return (
    <div
      role="status"
      className="border-line bg-warn-bg text-warn-ink flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3 text-sm sm:px-8"
    >
      <p>
        <span className="font-semibold">Servidor indisponível no momento.</span> Mostrando os
        últimos dados carregados; importar e atualizar voltam quando a conexão retornar.
      </p>
      <RetryButton />
    </div>
  );
}

/** Lugar da carteira quando ela nunca chegou a carregar porque o servidor caiu. */
export function PortfolioUnavailable() {
  return (
    <section className="bg-surface rounded-2xl px-6 py-12 text-center sm:px-12">
      <h1 className="font-display text-2xl font-semibold sm:text-3xl">
        Não foi possível carregar sua carteira agora
      </h1>
      <p className="text-muted mx-auto mt-3 max-w-prose">
        O servidor não respondeu. Seus lançamentos continuam salvos e aparecem assim que ele voltar.
      </p>
      <RetryButton className="mt-6" />
    </section>
  );
}
