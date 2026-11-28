"use client";

import { useId, useState } from "react";

import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import type { Resource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { AssetProfile, AssetProfileInput } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";

const FIELD =
  "border-line bg-bg focus-visible:outline-brand w-full min-w-0 rounded-lg border px-2.5 py-1.5 text-sm focus-visible:outline-2";
const BUTTON =
  "border-line bg-surface hover:bg-mist focus-visible:outline-brand rounded-full border px-4 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60";

type RegionChoice = "auto" | "nacional" | "internacional";

function suggestionMessage(result: api.ProfileSuggestion): string {
  const parts = [
    result.filled === 0
      ? "Nada novo para preencher."
      : result.filled === 1
        ? "1 ativo ganhou setor e segmento."
        : `${result.filled} ativos ganharam setor e segmento.`,
  ];
  if (result.kept > 0) parts.push(`${result.kept} já estava(m) completo(s).`);
  if (result.failed.length > 0) {
    parts.push(`A B3 não respondeu para ${result.failed.join(", ")} agora.`);
  }
  return parts.join(" ");
}

/**
 * Cadastro dos ativos (ADR 0012): setor (ramo), segmento, gestora e região de cada ativo
 * da carteira em uso. "Sugerir pela B3" preenche só o setor e o segmento vazios das
 * ações; FIIs e o resto são preenchidos aqui. Cada linha salva sozinha.
 */
export function ProfileEditor({
  state,
  reload,
}: {
  state: Resource<AssetProfile[]>;
  reload: () => Promise<void>;
}) {
  const { retry } = usePortfolio();
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const listId = useId();

  if (state.kind === "loading") {
    return <p className="text-muted text-sm">Carregando o cadastro…</p>;
  }
  if (state.kind === "error") {
    return <LoadError message={state.message} onRetry={reload} />;
  }
  const items = state.data;
  const known = (pick: (item: AssetProfile) => string | null) =>
    [...new Set(items.map(pick).filter((v): v is string => Boolean(v)))].sort((a, b) =>
      a.localeCompare(b, "pt-BR"),
    );

  const suggest = async () => {
    setBusy(true);
    setMessage(null);
    try {
      setMessage(suggestionMessage(await api.suggestAssetProfiles()));
      await reload();
    } catch (error) {
      if (error instanceof api.UnauthorizedError) {
        await retry();
        return;
      }
      setMessage(error instanceof Error ? error.message : "Não foi possível buscar agora.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted max-w-prose text-sm">
          A B3 sugere o setor e o segmento das ações, enviando só os códigos de 4 letras; o que você
          escreveu nunca é trocado. Gestora e FIIs, preencha aqui.
        </p>
        <button type="button" onClick={() => void suggest()} disabled={busy} className={BUTTON}>
          {busy ? "Buscando na B3…" : "Sugerir pela B3"}
        </button>
      </div>
      <p role="status" className="text-ink text-sm empty:hidden">
        {message ?? ""}
      </p>
      {items.length === 0 ? (
        <p className="text-muted text-sm">Nenhum ativo nesta carteira ainda.</p>
      ) : (
        <ul className="divide-line @container flex flex-col divide-y">
          {items.map((item) => (
            // A chave muda quando o dado salvo muda (sugestão da B3, outra aba): a linha
            // recomeça do salvo e nunca regrava um valor velho por cima do novo.
            <ProfileRow
              key={`${item.ticker}|${item.sector}|${item.segment}|${item.manager}|${item.region_auto ? "auto" : item.region}`}
              item={item}
              listId={listId}
              reload={reload}
              onSaved={(ticker) => setMessage(`${ticker}: cadastro salvo.`)}
            />
          ))}
        </ul>
      )}
      <datalist id={`${listId}-setor`}>
        {known((i) => i.sector).map((v) => (
          <option key={v} value={v} />
        ))}
      </datalist>
      <datalist id={`${listId}-segmento`}>
        {known((i) => i.segment).map((v) => (
          <option key={v} value={v} />
        ))}
      </datalist>
      <datalist id={`${listId}-gestora`}>
        {known((i) => i.manager).map((v) => (
          <option key={v} value={v} />
        ))}
      </datalist>
    </div>
  );
}

function ProfileRow({
  item,
  listId,
  reload,
  onSaved,
}: {
  item: AssetProfile;
  listId: string;
  reload: () => Promise<void>;
  /** A linha é recriada com o dado novo: a confirmação fica no aviso do cadastro. */
  onSaved: (ticker: string) => void;
}) {
  const initial = {
    sector: item.sector ?? "",
    segment: item.segment ?? "",
    manager: item.manager ?? "",
    region: (item.region_auto ? "auto" : item.region) as RegionChoice,
  };
  const [form, setForm] = useState(initial);
  const [status, setStatus] = useState<{ ok: boolean; text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const { retry } = usePortfolio();
  const changed = JSON.stringify(form) !== JSON.stringify(initial);
  const autoLabel = item.region_auto
    ? `Automática (${item.region === "nacional" ? "nacional" : "internacional"})`
    : "Automática";

  const save = async () => {
    setSaving(true);
    setStatus(null);
    const input: AssetProfileInput = {
      sector: form.sector || null,
      segment: form.segment || null,
      manager: form.manager || null,
      region: form.region === "auto" ? null : form.region,
    };
    try {
      await api.saveAssetProfile(item.ticker, input);
      onSaved(item.ticker);
      await reload();
    } catch (error) {
      if (error instanceof api.UnauthorizedError) {
        await retry(); // sessão expirada: a moldura leva ao login
        return;
      }
      setStatus({
        ok: false,
        text: error instanceof Error ? error.message : "Não foi possível salvar.",
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <li className="py-3">
      {/* Um grupo por ativo: o leitor de tela anuncia "ITSA4 Ações, Setor" em cada campo. */}
      <fieldset className="m-0 flex min-w-0 flex-col gap-2 border-0 p-0">
        <legend className="text-sm">
          <span className="font-semibold">{item.ticker}</span>{" "}
          <span className="text-muted">{CLASS_LABEL[item.asset_class]}</span>
        </legend>
        <div className="grid grid-cols-1 gap-2 @md:grid-cols-2 @3xl:grid-cols-4">
          {(
            [
              ["sector", "Setor", "setor"],
              ["segment", "Segmento", "segmento"],
              ["manager", "Gestora", "gestora"],
            ] as const
          ).map(([key, label, list]) => (
            <label key={key} className="flex flex-col gap-1 text-xs">
              <span className="text-muted">{label}</span>
              <input
                value={form[key]}
                maxLength={key === "manager" ? 80 : 60}
                list={`${listId}-${list}`}
                onChange={(event) => setForm({ ...form, [key]: event.target.value })}
                className={FIELD}
              />
            </label>
          ))}
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-muted">Região</span>
            <select
              value={form.region}
              onChange={(event) => setForm({ ...form, region: event.target.value as RegionChoice })}
              className={FIELD}
            >
              <option value="auto">{autoLabel}</option>
              <option value="nacional">Nacional</option>
              <option value="internacional">Internacional</option>
            </select>
          </label>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => void save()}
            disabled={!changed || saving}
            className={BUTTON}
            aria-label={`Salvar o cadastro de ${item.ticker}`}
          >
            {saving ? "Salvando…" : "Salvar"}
          </button>
          <span
            role="status"
            className={`text-sm ${status?.ok === false ? "text-loss" : "text-muted"}`}
          >
            {status?.text ?? ""}
          </span>
        </div>
      </fieldset>
    </li>
  );
}
