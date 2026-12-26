"use client";

import Link from "next/link";
import { useState } from "react";

import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { isSnoozed, needsSecurityNotice, readSnooze, saveSnooze } from "@/lib/security-notice";

/**
 * Faixa "Proteja sua conta (2 min)" em qualquer tela, enquanto a verificação em duas etapas
 * está desligada. Leva à segurança em Conta. "Agora não" esconde por alguns dias neste
 * navegador (preferência de tela, por pessoa) e, escondida, nem consulta a API. `twoFactor`
 * vem com a sessão: a faixa já nasce no lugar, sem empurrar a tela. Sem ele (logo depois do
 * login), consulta; falha ao ler: nada.
 */
export function SecurityNotice({ email, twoFactor }: { email: string; twoFactor?: boolean }) {
  // Lido na montagem: o servidor não sabe o que este navegador guardou.
  const [snoozed, setSnoozed] = useState(() => isSnoozed(readSnooze(email), new Date()));
  if (snoozed || twoFactor === true) return null;
  const snooze = () => {
    saveSnooze(email, new Date());
    setSnoozed(true);
    // O botão sumiu com o foco: o teclado e o leitor de tela voltam ao conteúdo.
    document.getElementById("conteudo")?.focus();
  };
  return twoFactor === false ? <Banner onSnooze={snooze} /> : <TwoFactorOff onSnooze={snooze} />;
}

function TwoFactorOff({ onSnooze }: { onSnooze: () => void }) {
  const twoFactor = useResource(api.getTwoFactor);
  if (twoFactor.state.kind !== "ready") return null;
  if (!needsSecurityNotice({ twoFactor: twoFactor.state.data.enabled })) return null;
  return <Banner onSnooze={onSnooze} />;
}

function Banner({ onSnooze }: { onSnooze: () => void }) {
  return (
    <div className="w-full max-w-[1600px] px-4 pt-4 sm:px-6 lg:px-8 lg:pt-6 print:hidden">
      <section
        aria-labelledby="proteja-conta"
        className="bg-warn-bg text-warn-ink flex flex-wrap items-center justify-between gap-x-5 gap-y-1 rounded-2xl px-4 py-2 text-sm sm:py-3"
      >
        <p>
          <strong id="proteja-conta">Proteja sua conta (2 min).</strong>{" "}
          <span className="max-sm:sr-only">
            Ligue a verificação em duas etapas: quem descobrir a senha ainda não entra.
          </span>
        </p>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
          <Link
            href="/conta?aba=seguranca"
            className="inline-flex items-center font-semibold underline underline-offset-2"
          >
            Proteger agora
          </Link>
          <button
            type="button"
            onClick={onSnooze}
            className="font-medium underline underline-offset-2"
          >
            Agora não
          </button>
        </div>
      </section>
    </div>
  );
}
