"use client";

import Link from "next/link";
import { useState } from "react";

import { LoadError } from "@/components/load-error";
import { PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatDate } from "@/lib/format";

import { MonthReport } from "./month-report";
import { FamilyOverviewCard } from "./family-overview";
import { ShareForm } from "./share-form";
import { SharedPortfolio } from "./shared-portfolio";
import { BTN_SECONDARY, CARD } from "@/components/ui";

const ROW = "flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0 last:pb-0";

const when = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

export function FamilyView() {
  const { state, reload } = useResource(api.getShares);
  const [open, setOpen] = useState<string | null>(null);
  const [report, setReport] = useState<string | null>(null);

  if (state.kind === "loading") {
    return (
      <div
        key="carregando"
        role="status"
        aria-label="Carregando os acessos"
        className="animate-pulse"
      >
        <div className="bg-surface h-dvh rounded-2xl" />
      </div>
    );
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;

  const viewing = state.data.received.find((item) => item.id === open);
  if (viewing) {
    return <SharedPortfolio key={viewing.id} share={viewing} onBack={() => setOpen(null)} />;
  }

  const reading = state.data.received.find((item) => item.id === report);
  if (reading) {
    return <MonthReport key={reading.id} shareId={reading.id} onBack={() => setReport(null)} />;
  }

  return (
    <div className="flex max-w-3xl flex-col gap-5">
      <h1 className="sr-only">Família</h1>
      <p className="text-muted max-w-prose">
        Mostre uma carteira a alguém da família, <strong className="text-ink">só para ver</strong>:
        posições, investimentos e proventos. Finanças e o relatório do mês só entram se você
        permitir. Você tira o acesso quando quiser, e cada vez que a pessoa abre fica registrado na
        sua conta.
      </p>

      <section aria-labelledby="relatorio-familia" className={CARD}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0 flex-1 basis-64">
            <h2 id="relatorio-familia" className="font-display text-lg font-semibold">
              Relatório do mês
            </h2>
            <p className="text-muted text-sm">
              Patrimônio, proventos, metas e gastos do mês numa página, para ler junto, imprimir ou
              guardar em PDF.
            </p>
          </div>
          <Link href="/familia/relatorio" className={BTN_SECONDARY}>
            Abrir o relatório
          </Link>
        </div>
      </section>

      <section aria-labelledby="folha-familia" className={CARD}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0 flex-1 basis-64">
            <h2 id="folha-familia" className="font-display text-lg font-semibold">
              Folha para a família
            </h2>
            <p className="text-muted text-sm">
              Onde está cada conta e investimento, para imprimir e guardar. Sem senhas.
            </p>
          </div>
          <Link href="/familia/folha" className={BTN_SECONDARY}>
            Abrir a folha
          </Link>
        </div>
      </section>

      {state.data.received.length > 0 && <FamilyOverviewCard />}

      {/* Só as listas com alguém: no primeiro uso, o formulário vem logo depois do texto
          (em vez de dois cartões vazios antes dele). */}
      {state.data.received.length > 0 && (
        <section aria-labelledby="recebidas" className={CARD}>
          <h2 id="recebidas" className="font-display text-lg font-semibold">
            Compartilhadas com você
          </h2>
          <ul className="divide-line flex flex-col divide-y">
            {state.data.received.map((item) => (
              <li key={item.id} className={ROW}>
                <div className="min-w-0">
                  <p className="font-semibold break-words">{item.portfolio_name}</p>
                  <p className="text-muted text-sm break-all">de {item.owner_email}</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button type="button" onClick={() => setOpen(item.id)} className={PRIMARY}>
                    Ver carteira
                  </button>
                  {item.allow_report && (
                    <button
                      type="button"
                      onClick={() => setReport(item.id)}
                      className={BTN_SECONDARY}
                    >
                      Relatório do mês
                    </button>
                  )}
                  <RemoveButton
                    label="Deixar de ver"
                    question="Deixar de ver?"
                    onConfirm={() => api.removeShare(item.id).then(reload)}
                  />
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {state.data.given.length > 0 && (
        <section aria-labelledby="dadas" className={CARD}>
          <h2 id="dadas" className="font-display text-lg font-semibold">
            Quem vê as suas
          </h2>
          <ul className="divide-line flex flex-col divide-y">
            {state.data.given.map((item) => (
              <li key={item.id} className={ROW}>
                <div className="min-w-0">
                  <p className="font-semibold break-all">{item.email}</p>
                  <p className="text-muted text-sm">
                    vê “{item.portfolio_name}” desde {formatDate(item.created_at.slice(0, 10))}
                    {item.allow_quotes ? ", com cotações" : ""}
                    {item.allow_finance ? ", com os totais de Finanças" : ""}
                    {item.allow_report ? ", com o relatório do mês" : ""} ·{" "}
                    {item.last_viewed_at
                      ? `abriu em ${when.format(new Date(item.last_viewed_at))}`
                      : "ainda não abriu"}
                  </p>
                </div>
                <RemoveButton
                  label="Tirar acesso"
                  question="Tirar o acesso?"
                  onConfirm={() => api.removeShare(item.id).then(reload)}
                />
              </li>
            ))}
          </ul>
        </section>
      )}

      <ShareForm onShared={reload} />

      {state.data.received.length === 0 && (
        <p className="text-muted text-sm">
          Para ver a carteira de outra pessoa, ela informa o e-mail da sua conta na tela Família
          dela. A carteira aparece aqui.
        </p>
      )}
    </div>
  );
}

/** Um clique pergunta, o segundo faz. */
function RemoveButton({
  label,
  question,
  onConfirm,
}: {
  label: string;
  question: string;
  onConfirm: () => Promise<void>;
}) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      await onConfirm();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível concluir.");
      setBusy(false);
    }
  }

  if (!asking) {
    return (
      <button type="button" onClick={() => setAsking(true)} className={BTN_SECONDARY}>
        {label}
      </button>
    );
  }
  return (
    <div role="group" aria-label={question} className="flex flex-wrap items-center gap-2 text-sm">
      <span>{question}</span>
      <button
        type="button"
        disabled={busy}
        onClick={() => void confirm()}
        className={BTN_SECONDARY}
      >
        Sim
      </button>
      <button
        type="button"
        disabled={busy}
        onClick={() => setAsking(false)}
        className={BTN_SECONDARY}
      >
        Não
      </button>
      {error && (
        <span role="alert" className="text-loss">
          {error}
        </span>
      )}
    </div>
  );
}
