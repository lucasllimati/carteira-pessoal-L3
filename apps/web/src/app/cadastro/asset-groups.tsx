"use client";

import { useId, useState } from "react";

import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { groupText } from "@/lib/income-groups";
import { BTN_SECONDARY } from "@/components/ui";

const FIELD =
  "border-line bg-bg focus-visible:outline-brand w-28 rounded-xl border px-2.5 py-1.5 text-sm uppercase focus-visible:outline-2";
const LINK =
  "text-muted hover:text-ink focus-visible:outline-brand rounded-sm font-medium hover:underline focus-visible:outline-2 disabled:opacity-60";

/**
 * Códigos agrupados nos proventos (ADR 0029): direitos e recibos de subscrição (HGLG12,
 * HGLG13) contam com o ativo principal nos totais, sozinhos pela raiz do código. Aqui a
 * pessoa agrupa o que a regra não pegou ou deixa um código separado. Nada muda no extrato,
 * na posição nem no IR.
 */
export function AssetGroups() {
  const groups = useResource(api.listAssetGroups);
  const { retry } = usePortfolio();
  const [form, setForm] = useState({ ticker: "", parent: "" });
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const id = useId();

  const run = async (action: () => Promise<unknown>, text: string): Promise<boolean> => {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      setMessage({ ok: true, text });
      await groups.reload();
      return true;
    } catch (error) {
      if (error instanceof api.UnauthorizedError) await retry();
      else
        setMessage({ ok: false, text: error instanceof Error ? error.message : "Não deu certo." });
      return false;
    } finally {
      setBusy(false);
    }
  };

  const submit = async () => {
    const ticker = form.ticker.trim().toUpperCase();
    const parent = form.parent.trim().toUpperCase();
    const ok = await run(
      () => api.setAssetGroup(ticker, parent),
      `${ticker} passa a contar com ${parent} nos proventos.`,
    );
    if (ok) setForm({ ticker: "", parent: "" });
  };

  return (
    <section aria-labelledby={id} className="border-line flex flex-col gap-3 border-t pt-4">
      <div>
        <h3 id={id} className="font-semibold">
          Proventos agrupados
        </h3>
        <p className="text-muted max-w-prose text-sm">
          Direitos e recibos de subscrição (como HGLG12 e HGLG13) já contam com o ativo principal
          nos totais de proventos, com o detalhe de cada código. Agrupe aqui o que não foi
          reconhecido sozinho, ou deixe um código separado. O extrato, a posição e o imposto
          continuam com o código original.
        </p>
      </div>
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted">Código</span>
          <input
            value={form.ticker}
            maxLength={12}
            onChange={(event) => setForm({ ...form, ticker: event.target.value })}
            className={FIELD}
            placeholder="HGLG13"
          />
        </label>
        <span aria-hidden="true" className="text-muted pb-2">
          conta com
        </span>
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted">Ativo principal</span>
          <input
            value={form.parent}
            maxLength={12}
            onChange={(event) => setForm({ ...form, parent: event.target.value })}
            className={FIELD}
            placeholder="HGLG11"
          />
        </label>
        <button
          type="submit"
          disabled={busy || !form.ticker.trim() || !form.parent.trim()}
          className={BTN_SECONDARY}
        >
          Agrupar
        </button>
      </form>
      <p
        role="status"
        className={`text-sm empty:hidden ${message?.ok === false ? "text-loss" : "text-ink"}`}
      >
        {message?.text ?? ""}
      </p>
      {groups.state.kind === "error" ? (
        <LoadError message={groups.state.message} onRetry={groups.reload} />
      ) : groups.state.kind === "ready" && groups.state.data.length > 0 ? (
        <ul className="divide-line flex flex-col divide-y text-sm">
          {groups.state.data.map((group) => (
            <li key={group.ticker} className="flex items-center justify-between gap-3 py-2">
              <span>{groupText(group)}</span>
              {group.automatic ? (
                <button
                  type="button"
                  onClick={() =>
                    void run(
                      () => api.setAssetGroup(group.ticker, group.ticker),
                      `${group.ticker} fica separado nos proventos.`,
                    )
                  }
                  disabled={busy}
                  aria-label={`Deixar ${group.ticker} separado de ${group.parent}`}
                  className={LINK}
                >
                  Deixar separado
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() =>
                    void run(
                      () => api.removeAssetGroup(group.ticker),
                      `Escolha de ${group.ticker} desfeita: vale o agrupamento automático.`,
                    )
                  }
                  disabled={busy}
                  aria-label={`Desfazer a escolha de ${group.ticker}`}
                  className={LINK}
                >
                  Desfazer
                </button>
              )}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
