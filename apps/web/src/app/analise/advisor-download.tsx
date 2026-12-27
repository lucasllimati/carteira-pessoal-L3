"use client";

import { useState } from "react";

import { Modal } from "@/components/modal";
import type { Portfolio, WatchItem } from "@/lib/api";
import { advisorFile, downloadAdvisorSummary } from "@/lib/advisor";
import type { CurrencyCode } from "@/lib/format";
import { BTN_PRIMARY, BTN_SECONDARY } from "@/components/ui";

/**
 * Botão do resumo para o `/assessor`. Antes de baixar, diz para onde o conteúdo vai (a
 * Anthropic, empresa da IA, e o histórico local do assistente), em texto sem o nome da
 * ferramenta (revisão 2026-12-14), e deixa escolher entre o resumo sem valores (padrão) e o
 * completo.
 */
export function AdvisorDownload({
  portfolio,
  watch,
  currency,
}: {
  portfolio: Portfolio;
  watch: WatchItem[];
  /** `null` = as duas moedas, uma ao lado da outra no arquivo. */
  currency: CurrencyCode | null;
}) {
  const [open, setOpen] = useState(false);
  const [withValues, setWithValues] = useState(false);

  function download() {
    const now = new Date();
    downloadAdvisorSummary(
      advisorFile(portfolio, watch, currency, now.toISOString(), { withValues }),
      now,
    );
    setOpen(false);
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={`${BTN_SECONDARY} shrink-0 max-sm:px-4`}
      >
        <span>
          Resumo<span className="max-sm:sr-only"> para o assessor</span>
        </span>
      </button>
      <Modal open={open} onClose={() => setOpen(false)} title="Resumo para o assessor">
        <div className="flex flex-col gap-4 text-sm">
          <p>
            Gera um arquivo no seu computador com a carteira em{" "}
            {currency === null ? "reais e em dólares" : currency === "BRL" ? "reais" : "dólares"},
            para pedir uma análise ao assistente de IA (o comando <code>/assessor</code>, usado por
            quem administra o app). O download não passa pelo servidor.
          </p>
          <p className="bg-warn-bg text-warn-ink rounded-xl p-3">
            Ao usar o arquivo com o assistente, o conteúdo vai para a Anthropic (a empresa da IA
            Claude) e fica no histórico do assistente neste computador. Guarde o arquivo fora da
            pasta do projeto e apague quando não precisar mais.
          </p>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 font-semibold">O que entra no arquivo</legend>
            <label className="border-line has-[:checked]:border-brand flex cursor-pointer gap-3 rounded-xl border p-3">
              <input
                type="radio"
                name="advisor-scope"
                checked={!withValues}
                onChange={() => setWithValues(false)}
                className="accent-brand mt-0.5"
              />
              <span>
                <span className="font-semibold">Sem valores (recomendado)</span>
                <span className="text-muted block">
                  Percentuais, metas, preço teto e cotações; a distância ao preço médio e o
                  resultado de cada ativo vão em faixas (ex.: 20% a 30%). O assessor pergunta quanto
                  você vai aportar.
                </span>
              </span>
            </label>
            <label className="border-line has-[:checked]:border-brand flex cursor-pointer gap-3 rounded-xl border p-3">
              <input
                type="radio"
                name="advisor-scope"
                checked={withValues}
                onChange={() => setWithValues(true)}
                className="accent-brand mt-0.5"
              />
              <span>
                <span className="font-semibold">Completo</span>
                <span className="text-muted block">
                  Inclui quantidades, preço médio, valores em dinheiro, proventos e as notas da
                  lista de acompanhamento.
                </span>
              </span>
            </label>
          </fieldset>
          <div className="flex flex-wrap justify-end gap-2">
            <button type="button" onClick={() => setOpen(false)} className={BTN_SECONDARY}>
              Cancelar
            </button>
            <button type="button" onClick={download} className={BTN_PRIMARY}>
              Baixar resumo
            </button>
          </div>
        </div>
      </Modal>
    </>
  );
}
