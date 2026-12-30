"use client";

import Link from "next/link";
import { useCallback, useId, useState } from "react";

import { Pulse } from "@/components/card";
import { BrokerSelect } from "@/components/broker-select";
import { LoadError } from "@/components/load-error";
import { BTN_PRIMARY, FIELD, LABEL } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { AssetProfile, TradeItem } from "@/lib/api";
import { type AssetBrokers, assetBrokers, joinNames } from "@/lib/brokers";
import { categoryOptions, MAX_CATEGORY, sameCategory } from "@/lib/asset-category";
import { fieldApplies } from "@/lib/distribution";
import { count } from "@/lib/plural";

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
 * onde ver os outros. A corretora escolhida aqui vai para as compras e vendas do ativo.
 */
export function AssetProfileForm({
  ticker,
  trades,
  onSaved,
  onBroker,
}: {
  ticker: string;
  /** Os lançamentos da carteira; `null` enquanto não chegam (ou se a leitura falhar). */
  trades: TradeItem[] | null;
  onSaved: () => Promise<void>;
  /** A corretora mudou nos lançamentos: o histórico da tela relê as linhas. */
  onBroker: () => Promise<void>;
}) {
  const load = useCallback(() => loadProfile(ticker), [ticker]);
  const profile = useResource(load);
  // Só para sugerir as categorias que já existem: se falhar, o campo continua livre.
  const others = useResource(api.getAssetProfiles);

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
      others={others.state.kind === "ready" ? others.state.data : []}
      trades={trades}
      onSaved={async () => {
        await Promise.all([profile.reload(), others.reload(), onSaved()]);
      }}
      onBroker={onBroker}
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

function ProfileFields({
  item,
  others,
  trades,
  onSaved,
  onBroker,
}: {
  item: AssetProfile;
  /** O cadastro dos ativos abertos, para sugerir as categorias já usadas. */
  others: AssetProfile[];
  /** Os lançamentos da carteira; `null` enquanto não chegam (ou se a leitura falhar). */
  trades: TradeItem[] | null;
  onSaved: () => Promise<void>;
  onBroker: () => Promise<void>;
}) {
  const own = trades === null ? null : assetBrokers(trades, item.ticker);
  // `null` = a pessoa não mexeu: salvar o cadastro não toca nos lançamentos.
  const categoryId = useId();
  const [broker, setBroker] = useState<string | null>(null);
  const [onlyMissing, setOnlyMissing] = useState(false);
  const [draft, setDraft] = useState<Draft>(() => savedDraft(item));
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      const category = sameCategory(
        draft.category,
        others.filter((other) => other.ticker !== item.ticker),
      );
      await api.saveAssetProfile(item.ticker, draftInput({ ...draft, category }));
      setDraft((current) => ({ ...current, category }));
      const name = broker?.trim();
      if (name && own) {
        const updated = await api.setTradesBroker(onlyMissing ? own.missing : own.ids, name);
        setBroker(null);
        setOnlyMissing(false);
        setMessage({
          ok: true,
          text: `Cadastro salvo. ${name} em ${count(updated, "lançamento")} de ${item.ticker}.`,
        });
        await Promise.all([onSaved(), onBroker()]);
        return;
      }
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
        {/* Deu lugar às classes: só quem já escreveu uma ainda a vê, para trocar ou apagar. */}
        {item.category && (
          <div className="flex min-w-0 flex-col gap-1 sm:col-span-2">
            <label className={LABEL}>
              Categoria (sua)
              <input
                value={draft.category}
                maxLength={MAX_CATEGORY}
                list={`${categoryId}-lista`}
                aria-describedby={`${categoryId}-ajuda`}
                placeholder="Escolha ou escreva uma nova"
                onChange={(event) => setDraft({ ...draft, category: event.target.value })}
                className={FIELD}
              />
            </label>
            <datalist id={`${categoryId}-lista`}>
              {categoryOptions(others).map((name) => (
                <option key={name} value={name} />
              ))}
            </datalist>
            <p id={`${categoryId}-ajuda`} className="text-muted text-xs">
              O nome que você quiser, para agrupar os ativos em Análise → Risco. O imposto e as
              metas continuam seguindo a classe.
            </p>
          </div>
        )}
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
        {own !== null && own.ids.length > 0 && (
          <BrokerField
            ticker={item.ticker}
            own={own}
            trades={trades ?? []}
            broker={broker}
            onBroker={setBroker}
            onlyMissing={onlyMissing}
            onOnlyMissing={setOnlyMissing}
          />
        )}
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

/** A corretora das compras e vendas do ativo: escolher uma vale para todas ao salvar. */
export function BrokerField({
  ticker,
  own,
  trades,
  broker,
  onBroker,
  onlyMissing,
  onOnlyMissing,
}: {
  ticker: string;
  own: AssetBrokers;
  trades: TradeItem[];
  broker: string | null;
  onBroker: (name: string | null) => void;
  onlyMissing: boolean;
  onOnlyMissing: (value: boolean) => void;
}) {
  const same = own.names.length === 1 && own.missing.length === 0 ? own.names[0] : "";
  const others = own.names.filter((name) => name !== broker?.trim());
  const changing = broker !== null && broker.trim() !== "" && broker !== same;
  const chosen = onlyMissing ? own.missing.length : own.ids.length;
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <BrokerSelect
        label="Corretora"
        empty={
          own.names.length === 0
            ? "Não informada"
            : `Manter como está (${joinNames([...own.names, ...(own.missing.length > 0 ? ["sem corretora"] : [])])})`
        }
        value={broker ?? same}
        onChange={(name) => onBroker(name === same ? null : name)}
        trades={trades}
      />
      {changing && own.missing.length > 0 && others.length > 0 && (
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={onlyMissing}
            onChange={(event) => onOnlyMissing(event.target.checked)}
            className="accent-brand size-4"
          />
          Só nos que estão sem corretora ({own.missing.length})
        </label>
      )}
      <p
        role="status"
        className={
          changing && !onlyMissing && others.length > 0
            ? "bg-warn-bg text-warn-ink rounded-xl p-3 text-sm"
            : "text-muted text-xs"
        }
      >
        {changing
          ? `Ao salvar, ${broker.trim()} vai para ${count(chosen, "lançamento")} de ${ticker}${
              !onlyMissing && others.length > 0 ? `, no lugar de ${joinNames(others)}` : ""
            }.`
          : "Vale para todas as compras e vendas deste ativo. Para mudar uma só, use Editar no histórico."}
      </p>
    </div>
  );
}
