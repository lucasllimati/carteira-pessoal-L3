"use client";

import { useEffect, useMemo, useState } from "react";

import { CurrencySwitch } from "@/components/currency-switch";
import { EmptyScreen } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { usePortfolio } from "@/components/portfolio-provider";
import { PortfolioUnavailable } from "@/components/service-status";
import { BTN_PRIMARY } from "@/components/ui";
import { useAssetProfiles } from "@/components/use-asset-profiles";
import type { CurrencyCode } from "@/lib/format";

import { type Drafts, pendingDrafts, savedDraft, ProfileEditor } from "./profile-editor";
import { ProfileTable } from "./profile-table";
import { Pulse } from "@/components/card";

/**
 * Cadastro dos ativos (Posições → Cadastro dos ativos; ADR 0012): a tabela com o que falta
 * e o editor num modal. O rascunho fica aqui para sobreviver a fechar e reabrir o editor,
 * e o navegador pergunta antes de sair da página com alteração não salva.
 */
const EMPTY = (
  <EmptyScreen title="O cadastro começa pelos ativos">
    Aqui você confere setor, segmento, gestora e CNPJ de cada ativo da carteira. Eles entram quando
    você importa o extrato da B3 ou lança uma compra.
  </EmptyScreen>
);

export function RegistryView() {
  const { data, hidden, offline, status } = usePortfolio();
  const profiles = useAssetProfiles();
  const [editing, setEditing] = useState<{ focus: string | null } | null>(null);
  const [drafts, setDrafts] = useState<Drafts>({});
  const [chosen, setChosen] = useState<CurrencyCode>("BRL");
  const unsaved =
    profiles.state.kind === "ready" ? pendingDrafts(profiles.state.data, drafts).length : 0;
  useEffect(() => {
    if (unsaved === 0) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [unsaved]);
  const currencies = useMemo(
    () => [...new Set((data?.positions ?? []).map((p) => p.currency))] as CurrencyCode[],
    [data],
  );

  if (!data) {
    if (offline) return <PortfolioUnavailable />;
    return status.kind === "loading" ? (
      <Pulse label="Carregando o cadastro…" className="bg-surface h-72 rounded-2xl" />
    ) : (
      <div className="flex flex-col gap-6">
        <h1 className="sr-only">Cadastro dos ativos</h1>
        {EMPTY}
      </div>
    );
  }
  if (data.positions.length === 0) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="sr-only">Cadastro dos ativos</h1>
        {EMPTY}
      </div>
    );
  }
  const currency = currencies.includes(chosen) ? chosen : (currencies[0] ?? "BRL");
  const open = (focus: string | null = null) => setEditing({ focus });

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="sr-only">Cadastro dos ativos</h1>
          <p className="text-muted max-w-prose text-sm">
            Categoria, setor, segmento, gestora, administrador e região de cada ativo. É o que a
            Distribuição da carteira usa para agrupar, e vale em todas as suas carteiras. A
            categoria é sua: em &quot;Editar cadastro&quot;, escreva o nome que quiser.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <CurrencySwitch
            options={currencies}
            value={currency}
            onChange={setChosen}
            tone="surface"
          />
          <button type="button" onClick={() => open()} className={BTN_PRIMARY}>
            Editar cadastro
          </button>
        </div>
      </div>

      {unsaved > 0 && !editing && (
        <p className="bg-warn-bg text-warn-ink rounded-xl px-3 py-2 text-sm">
          {unsaved === 1
            ? "1 ativo com alteração não salva"
            : `${unsaved} ativos com alterações não salvas`}
          .{" "}
          <button
            type="button"
            onClick={() => open()}
            className="focus-visible:outline-brand rounded-sm font-semibold underline focus-visible:outline-2"
          >
            Abrir e salvar
          </button>
        </p>
      )}
      {profiles.state.kind === "error" && (
        <LoadError message={profiles.state.message} onRetry={profiles.reload} />
      )}

      <ProfileTable
        positions={data.positions}
        profiles={profiles.state.kind === "ready" ? profiles.state.data : []}
        loading={profiles.state.kind === "loading"}
        currency={currency}
        assetClass={null}
        hidden={hidden}
        onFix={open}
        onFill={(targets, field, value) => {
          const next: Drafts = { ...drafts };
          for (const item of targets) {
            next[item.ticker] = { ...(next[item.ticker] ?? savedDraft(item)), [field]: value };
          }
          setDrafts(next);
          open();
        }}
      />

      <Modal
        open={editing !== null}
        onClose={() => setEditing(null)}
        title="Cadastro dos ativos"
        wide
      >
        <ProfileEditor
          state={profiles.state}
          reload={profiles.reload}
          drafts={drafts}
          setDrafts={setDrafts}
          focus={editing?.focus ?? null}
          filling={profiles.filling}
        />
      </Modal>
    </div>
  );
}
