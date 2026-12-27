"use client";

import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_PRIMARY } from "@/components/ui";

/** O que sai do app quando as cotações estão ligadas. Uma frase só em todas as telas. */
export const QUOTES_PRIVACY =
  "Só os códigos dos ativos vão para o Yahoo Finance; quantidades e valores ficam aqui.";

export const QUOTES_BUTTON = "Ligar cotações";
export const QUOTES_LOADING = "Buscando cotações…";

type Tone = "plain" | "warn";

const TONE: Record<Tone, string> = {
  plain: "text-muted",
  warn: "bg-warn-bg text-warn-ink rounded-2xl p-4",
};

/**
 * Convite para ligar as cotações, igual em todas as telas: o que a pessoa passa a ver
 * (`reason`), a mesma frase de privacidade e o mesmo botão. `tone="warn"` é a faixa usada
 * quando a tela inteira depende das cotações.
 */
export function QuotesInviteView({
  reason,
  loading,
  onEnable,
  tone = "plain",
}: {
  reason: string;
  loading: boolean;
  onEnable: () => void;
  tone?: Tone;
}) {
  return (
    <div className={`flex flex-wrap items-center justify-between gap-3 text-sm ${TONE[tone]}`}>
      <p className="min-w-0 flex-1 basis-64">
        {reason} {QUOTES_PRIVACY}
      </p>
      <button type="button" onClick={onEnable} disabled={loading} className={BTN_PRIMARY}>
        {loading ? QUOTES_LOADING : QUOTES_BUTTON}
      </button>
    </div>
  );
}

/** {@link QuotesInviteView} ligado ao estado da carteira. */
export function QuotesInvite({ reason, tone }: { reason: string; tone?: Tone }) {
  const { setQuotes, status } = usePortfolio();
  return (
    <QuotesInviteView
      reason={reason}
      tone={tone}
      loading={status.kind === "loading"}
      onEnable={() => setQuotes(true)}
    />
  );
}
