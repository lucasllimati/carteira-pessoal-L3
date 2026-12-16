"use client";

import { useId, useState } from "react";

import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatQuantity } from "@/lib/format";
import { count, pick } from "@/lib/plural";
import { BTN_SECONDARY } from "@/components/ui";

const FIELD =
  "border-line bg-bg focus-visible:outline-brand w-28 rounded-xl border px-2.5 py-1.5 text-sm uppercase focus-visible:outline-2";

/**
 * Códigos que mudaram (de-para, ADR 0013): "TRPL4 agora é ISAE4" junta o histórico do
 * código antigo no novo, em todas as carteiras, com o mesmo custo (1 para 1). Importações
 * futuras com o código antigo entram já com o novo. "Desfazer" volta as linhas trocadas.
 */
export function TickerAliases({ onChanged }: { onChanged: () => Promise<void> }) {
  const aliases = useResource(api.listTickerAliases);
  const { refresh, retry, data, hidden } = usePortfolio();
  const [form, setForm] = useState({ old: "", new: "" });
  const [pending, setPending] = useState<{ old: string; new: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const id = useId();

  const done = async (text: string) => {
    setMessage({ ok: true, text });
    await Promise.all([aliases.reload(), onChanged(), refresh()]);
  };
  const failed = async (error: unknown) => {
    if (error instanceof api.UnauthorizedError) {
      await retry();
      return;
    }
    setMessage({ ok: false, text: error instanceof Error ? error.message : "Não deu certo." });
  };

  const held = (code: string) => {
    const position = data?.positions.find((p) => p.ticker === code);
    return position
      ? `${code}: ${formatQuantity(position.quantity, hidden)} nesta carteira`
      : `${code}: sem posição nesta carteira`;
  };

  const add = async () => {
    if (!pending) return;
    setBusy(true);
    setMessage(null);
    try {
      const result = await api.addTickerAlias(pending.old, pending.new);
      setForm({ old: "", new: "" });
      setPending(null);
      const twins =
        result.twins > 0
          ? ` Atenção: ${count(result.twins, "lançamento")} de ${result.new} ${pick(result.twins, "parece repetido", "parecem repetidos")} (mesmo lado, quantidade e preço em datas próximas, uma de cada código). Confira em Lançamentos.`
          : "";
      await done(
        `${result.old} agora é ${result.new}: ${count(result.rows, "registro")} (lançamentos, eventos e proventos) juntos.${twins}`,
      );
    } catch (error) {
      await failed(error);
    } finally {
      setBusy(false);
    }
  };

  const remove = async (old: string) => {
    setBusy(true);
    setMessage(null);
    try {
      await api.removeTickerAlias(old);
      await done(`Troca de ${old} desfeita: o que entrou com ${old} voltou a ${old}.`);
    } catch (error) {
      await failed(error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-labelledby={id} className="border-line flex flex-col gap-3 border-t pt-4">
      <div>
        <h3 id={id} className="font-semibold">
          Códigos que mudaram
        </h3>
        <p className="text-muted max-w-prose text-sm">
          Quando o mesmo papel passa a negociar com outro código (TRPL4 virou ISAE4), junte os dois:
          o histórico do antigo vai para o novo com o mesmo custo, em todas as carteiras, e
          importações futuras com o código antigo já entram com o novo. Só para troca de 1 para 1;
          com proporção diferente, lance um desdobro ou grupamento.
        </p>
      </div>
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          setMessage(null);
          setPending({
            old: form.old.trim().toUpperCase(),
            new: form.new.trim().toUpperCase(),
          });
        }}
      >
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted">Código antigo</span>
          <input
            value={form.old}
            maxLength={12}
            onChange={(event) => setForm({ ...form, old: event.target.value })}
            className={FIELD}
            placeholder="TRPL4"
          />
        </label>
        <span aria-hidden="true" className="text-muted pb-2">
          agora é
        </span>
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted">Código novo</span>
          <input
            value={form.new}
            maxLength={12}
            onChange={(event) => setForm({ ...form, new: event.target.value })}
            className={FIELD}
            placeholder="ISAE4"
          />
        </label>
        <button
          type="submit"
          disabled={busy || pending !== null || !form.old.trim() || !form.new.trim()}
          className={BTN_SECONDARY}
        >
          Juntar
        </button>
      </form>
      {pending ? (
        <div
          role="group"
          aria-label={`Confirmar a troca de ${pending.old} para ${pending.new}`}
          className="border-line bg-mist flex flex-col gap-2 rounded-lg border p-3 text-sm"
        >
          <p>
            Juntar <span className="font-semibold">{pending.old}</span> em{" "}
            <span className="font-semibold">{pending.new}</span>, em todas as carteiras? Só se for o
            mesmo papel: posição, preço médio e IR passam a ser um só.
          </p>
          <ul className="text-muted">
            <li>{held(pending.old)}</li>
            <li>{held(pending.new)}</li>
          </ul>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => void add()}
              disabled={busy}
              className={BTN_SECONDARY}
            >
              {busy ? "Juntando…" : `Juntar ${pending.old} em ${pending.new}`}
            </button>
            <button
              type="button"
              onClick={() => setPending(null)}
              disabled={busy}
              className="text-muted hover:text-ink focus-visible:outline-brand rounded-full px-4 py-2 text-sm font-medium focus-visible:outline-2"
            >
              Cancelar
            </button>
          </div>
        </div>
      ) : null}
      <p
        role="status"
        className={`text-sm empty:hidden ${message?.ok === false ? "text-loss" : "text-ink"}`}
      >
        {message?.text ?? ""}
      </p>
      {aliases.state.kind === "error" ? (
        <LoadError message={aliases.state.message} onRetry={aliases.reload} />
      ) : aliases.state.kind === "ready" && aliases.state.data.length > 0 ? (
        <ul className="divide-line flex flex-col divide-y text-sm">
          {aliases.state.data.map((alias) => (
            <li key={alias.old} className="flex items-center justify-between gap-3 py-2">
              <span>
                <span className="font-semibold">{alias.old}</span>{" "}
                <span className="text-muted">agora é</span>{" "}
                <span className="font-semibold">{alias.new}</span>
              </span>
              <button
                type="button"
                onClick={() => void remove(alias.old)}
                disabled={busy}
                aria-label={`Desfazer a troca de ${alias.old} para ${alias.new}`}
                className="text-muted hover:text-ink focus-visible:outline-brand rounded-sm font-medium hover:underline focus-visible:outline-2 disabled:opacity-60"
              >
                Desfazer
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
