"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { Pulse } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { BTN_PRIMARY, FIELD, LABEL } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { AssetProfile } from "@/lib/api";
import { fieldApplies } from "@/lib/distribution";

import { draftInput, savedDraft, type Draft, type RegionChoice } from "../cadastro/profile-editor";

const TEXT_FIELDS = [
  ["sector", "Setor", 60],
  ["segment", "Segmento", 60],
  ["manager", "Gestora", 80],
  ["administrator", "Administrador", 80],
  ["cnpj", "CNPJ", 18],
  ["legal_name", "Razão social", 120],
] as const;

/**
 * Cadastro de um ativo (o mesmo do Cadastro dos ativos, ADR 0012), salvo na hora. Vale
 * também para o ativo já vendido; o que nunca esteve na carteira volta 404 e a tela diz
 * onde ver os outros.
 */
export function AssetProfileForm({
  ticker,
  onSaved,
}: {
  ticker: string;
  onSaved: () => Promise<void>;
}) {
  const load = useCallback(() => loadProfile(ticker), [ticker]);
  const profile = useResource(load);

  if (profile.state.kind === "loading") {
    return <Pulse label="Carregando o cadastro…" className="bg-mist h-40 rounded-xl" />;
  }
  if (profile.state.kind === "error") {
    return <LoadError message={profile.state.message} onRetry={profile.reload} />;
  }
  const item = profile.state.data;
  if (item === null) {
    return (
      <p className="text-muted text-sm">
        Este código nunca esteve na carteira. Os ativos cadastrados ficam em{" "}
        <Link href="/cadastro" className="text-brand font-semibold underline">
          Cadastro dos ativos
        </Link>
        .
      </p>
    );
  }
  return (
    <ProfileFields
      // Pelo código: remontar depois de salvar apagaria o "Cadastro salvo.".
      key={item.ticker}
      item={item}
      onSaved={async () => {
        await Promise.all([profile.reload(), onSaved()]);
      }}
    />
  );
}

/** O cadastro, ou null quando o código nunca esteve na carteira (a API responde 404). */
export async function loadProfile(ticker: string): Promise<AssetProfile | null> {
  try {
    return await api.getAssetProfile(ticker);
  } catch (error) {
    if (error instanceof api.ApiError && error.status === 404) return null;
    throw error;
  }
}

function ProfileFields({ item, onSaved }: { item: AssetProfile; onSaved: () => Promise<void> }) {
  const [draft, setDraft] = useState<Draft>(() => savedDraft(item));
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      await api.saveAssetProfile(item.ticker, draftInput(draft));
      setMessage({ ok: true, text: "Cadastro salvo." });
      await onSaved();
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
    <form onSubmit={save} className="flex flex-col gap-4">
      <div className="grid gap-4 sm:grid-cols-2">
        {TEXT_FIELDS.filter(
          ([field]) =>
            (field !== "manager" && field !== "administrator") ||
            fieldApplies(item.asset_class, field) ||
            draft[field] !== "",
        ).map(([field, label, max]) => (
          <label key={field} className={LABEL}>
            {label}
            <input
              value={draft[field]}
              maxLength={max}
              onChange={(event) => setDraft({ ...draft, [field]: event.target.value })}
              className={FIELD}
            />
          </label>
        ))}
        <label className={LABEL}>
          Região
          <select
            value={draft.region}
            onChange={(event) => setDraft({ ...draft, region: event.target.value as RegionChoice })}
            className={FIELD}
          >
            <option value="auto">Automática ({item.region})</option>
            <option value="nacional">Nacional</option>
            <option value="internacional">Internacional</option>
          </select>
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" disabled={busy} className={BTN_PRIMARY}>
          {busy ? "Salvando…" : "Salvar cadastro"}
        </button>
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
