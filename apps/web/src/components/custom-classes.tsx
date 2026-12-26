"use client";

import { useState } from "react";

import * as api from "@/lib/api";
import type { AssetClass, CustomClass } from "@/lib/api";
import { CLASS_IDEAS } from "@/lib/class-key";
import { CLASS_LABEL, CLASSES_BY_CURRENCY } from "@/lib/classes";
import type { CurrencyCode } from "@/lib/format";

import { usePortfolio } from "./portfolio-provider";
import { FIELD, LABEL } from "./trade-form";
import { BTN_LINK, BTN_SECONDARY, CHIP } from "./ui";

const MAX_NAME = 40;

/**
 * Criar uma classe (ADR 0035): o nome é livre e a classe-base diz de qual o imposto segue.
 * Não é um `<form>`: aparece também dentro de outros formulários.
 */
export function NewClassFields({
  currency,
  base,
  onCreated,
  onCancel,
}: {
  currency: CurrencyCode;
  /** A classe de hoje do ativo, já escolhida como base. */
  base?: AssetClass;
  onCreated: (created: CustomClass) => Promise<void> | void;
  onCancel: () => void;
}) {
  const [name, setName] = useState("");
  const [chosen, setChosen] = useState<AssetClass>(base ?? CLASS_IDEAS[currency][0].base);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function create() {
    if (name.trim() === "") {
      setError("Dê um nome à classe.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onCreated(await api.createClass(name.trim(), currency, chosen));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível criar a classe.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      role="group"
      aria-label="Nova classe"
      className="border-line flex flex-col gap-4 rounded-xl border p-4"
    >
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-muted">Ideias</span>
        {CLASS_IDEAS[currency].map((idea) => (
          <button
            key={idea.name}
            type="button"
            aria-pressed={name === idea.name}
            onClick={() => {
              setName(idea.name);
              setChosen(idea.base);
            }}
            className={CHIP}
          >
            {idea.name}
          </button>
        ))}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className={LABEL}>
          Nome da classe
          <input
            value={name}
            maxLength={MAX_NAME}
            onChange={(event) => setName(event.target.value)}
            onKeyDown={(event) => {
              // Enter cria a classe, sem enviar o formulário em volta.
              if (event.key !== "Enter") return;
              event.preventDefault();
              if (!busy) void create();
            }}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Imposto igual ao de
          <select
            value={chosen}
            onChange={(event) => setChosen(event.target.value as AssetClass)}
            className={FIELD}
          >
            {CLASSES_BY_CURRENCY[currency].map((option) => (
              <option key={option} value={option}>
                {CLASS_LABEL[option]}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p className="text-muted text-xs">
        O nome vale para pesos, metas e gráficos. O imposto, a declaração e os proventos seguem a
        classe escolhida em &quot;Imposto igual ao de&quot;, que não muda depois. A classe é de
        investimentos em {currency === "BRL" ? "reais" : "dólares"}.
      </p>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => void create()}
          disabled={busy}
          className={BTN_SECONDARY}
        >
          {busy ? "Criando…" : "Criar classe"}
        </button>
        <button type="button" onClick={onCancel} className={BTN_LINK}>
          Cancelar
        </button>
      </div>
    </div>
  );
}

/** As classes criadas na moeda: criar, renomear e apagar (nos pesos-alvo). */
export function CustomClassManager({
  currency,
  custom,
}: {
  currency: CurrencyCode;
  custom: CustomClass[];
}) {
  const { refresh } = usePortfolio();
  const [creating, setCreating] = useState(false);
  const mine = custom.filter((c) => c.currency === currency);
  return (
    <section aria-label="Suas classes" className="border-line flex flex-col gap-3 border-t pt-4">
      {mine.length > 0 && (
        <ul className="divide-line flex flex-col divide-y text-sm">
          {mine.map((item) => (
            <ClassRow key={item.id} item={item} />
          ))}
        </ul>
      )}
      {creating ? (
        <NewClassFields
          currency={currency}
          onCreated={async () => {
            await refresh();
            setCreating(false);
          }}
          onCancel={() => setCreating(false)}
        />
      ) : (
        <button
          type="button"
          onClick={() => setCreating(true)}
          className={`${BTN_SECONDARY} self-start`}
        >
          Nova classe
        </button>
      )}
    </section>
  );
}

function ClassRow({ item }: { item: CustomClass }) {
  const { refresh } = usePortfolio();
  const [mode, setMode] = useState<"view" | "rename" | "delete">("view");
  const [name, setName] = useState(item.name);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const base = CLASS_LABEL[item.base_class];

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await refresh();
      setMode("view");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }
  const rename = () => run(() => api.renameClass(item.id, name.trim()));

  return (
    <li className="flex flex-col gap-2 py-2.5">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
        {mode === "rename" ? (
          <input
            aria-label={`Novo nome de ${item.name}`}
            value={name}
            maxLength={MAX_NAME}
            onChange={(event) => setName(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !busy && name.trim() !== "") void rename();
            }}
            className={`${FIELD} min-w-0 flex-1`}
          />
        ) : (
          <span className="min-w-0">
            <span className="font-semibold break-words">{item.name}</span>
            <span className="text-muted ml-2">imposto de {base}</span>
          </span>
        )}
        {mode === "view" && (
          <span className="flex gap-3">
            <button
              type="button"
              onClick={() => {
                setName(item.name);
                setMode("rename");
              }}
              aria-label={`Renomear ${item.name}`}
              className={BTN_LINK}
            >
              Renomear
            </button>
            <button
              type="button"
              onClick={() => setMode("delete")}
              aria-label={`Apagar ${item.name}`}
              className={BTN_LINK}
            >
              Apagar
            </button>
          </span>
        )}
      </div>
      {mode === "delete" && (
        <p className="text-muted">
          Os ativos e a meta desta classe voltam para {base}, em todas as suas carteiras. Nenhum
          lançamento é apagado.
        </p>
      )}
      {error && (
        <p role="alert" className="text-loss">
          {error}
        </p>
      )}
      {mode !== "view" && (
        <span className="flex gap-3">
          <button
            type="button"
            disabled={busy || (mode === "rename" && name.trim() === "")}
            onClick={() =>
              void (mode === "rename" ? rename() : run(() => api.deleteClass(item.id)))
            }
            className={BTN_SECONDARY}
          >
            {mode === "rename" ? "Salvar nome" : "Apagar classe"}
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("view");
              setError(null);
            }}
            className={BTN_LINK}
          >
            Cancelar
          </button>
        </span>
      )}
    </li>
  );
}
