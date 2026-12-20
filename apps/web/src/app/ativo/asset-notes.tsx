"use client";

import { useCallback, useState } from "react";

import { Pulse } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { BTN_PRIMARY, CARD, CARD_TITLE, FIELD, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";

import { loadProfile } from "./asset-profile-form";

const MAX = 1000;

/**
 * Anotações livres sobre o ativo (por que comprei, preço teto, o que acompanhar). Ficam no
 * cadastro do ativo, salvas à parte (o "Salvar cadastro" não as apaga); a API recusa
 * texto com cara de CPF ou conta. Ativo que nunca esteve na carteira não tem anotações.
 */
export function AssetNotes({ ticker }: { ticker: string }) {
  const load = useCallback(() => loadProfile(ticker), [ticker]);
  const profile = useResource(load);

  if (profile.state.kind === "ready" && profile.state.data === null) return null;
  return (
    <section aria-labelledby="anotacoes-ativo" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="anotacoes-ativo" className={CARD_TITLE}>
          Anotações
        </h2>
        <p className={SUBTITLE}>
          Só você vê. Não escreva CPF, conta ou senha: o texto vai no backup e na exportação.
        </p>
      </div>
      {profile.state.kind === "loading" && (
        <Pulse label="Carregando as anotações…" className="bg-mist h-24 rounded-xl" />
      )}
      {profile.state.kind === "error" && (
        <LoadError message={profile.state.message} onRetry={profile.reload} />
      )}
      {profile.state.kind === "ready" && profile.state.data && (
        <NotesForm
          key={profile.state.data.notes ?? ""}
          ticker={ticker}
          saved={profile.state.data.notes ?? ""}
        />
      )}
    </section>
  );
}

function NotesForm({ ticker, saved }: { ticker: string; saved: string }) {
  const [text, setText] = useState(saved);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [current, setCurrent] = useState(saved);

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      const profile = await api.saveAssetNotes(ticker, text);
      setCurrent(profile.notes ?? "");
      setText(profile.notes ?? "");
      setMessage({ ok: true, text: profile.notes ? "Anotações salvas." : "Anotações apagadas." });
    } catch (error) {
      setMessage({
        ok: false,
        text: error instanceof Error ? error.message : "Não foi possível salvar.",
      });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={save} className="flex flex-col gap-3">
      <label className="flex flex-col gap-1 text-sm font-medium">
        <span className="sr-only">Anotações sobre {ticker}</span>
        <textarea
          value={text}
          maxLength={MAX}
          rows={4}
          onChange={(event) => setText(event.target.value)}
          placeholder="Ex.: comprei pelos dividendos; preço teto R$ 12; rever no resultado do 3º trimestre."
          className={`${FIELD} min-h-24 resize-y`}
        />
      </label>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="submit"
          disabled={busy || text.trim() === current.trim()}
          className={BTN_PRIMARY}
        >
          {busy ? "Salvando…" : "Salvar anotações"}
        </button>
        <span className="text-muted text-xs tabular-nums">
          {text.length}/{MAX}
        </span>
        {message && (
          <p
            role={message.ok ? "status" : "alert"}
            className={message.ok ? "text-sm" : "text-loss text-sm"}
          >
            {message.text}
          </p>
        )}
      </div>
    </form>
  );
}
