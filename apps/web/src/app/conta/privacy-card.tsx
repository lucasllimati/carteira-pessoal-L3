"use client";

import { useId, useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { CARD, CARD_TITLE, FIELD, SUBTITLE } from "@/components/ui";
import {
  hideOnOpen,
  IDLE_CHOICES,
  IDLE_LABEL,
  idleMinutes,
  saveHideOnOpen,
  saveIdleMinutes,
  writeSharedActivity,
  type IdleMinutes,
} from "@/lib/privacy-prefs";

/**
 * Privacidade neste navegador: abrir sempre com os valores ocultos e sair sozinho depois de
 * um tempo parado. Vale só para este navegador e esta conta; nada vai para o servidor.
 */
export function PrivacyCard() {
  const { session } = usePortfolio();
  if (session.kind !== "signed-in") return null;
  return <Preferences key={session.account.email} email={session.account.email} />;
}

function Preferences({ email }: { email: string }) {
  const [hide, setHide] = useState(() => hideOnOpen(email));
  const [idle, setIdle] = useState<IdleMinutes>(() => idleMinutes(email));
  const id = useId();
  return (
    <section aria-labelledby={`${id}-title`} className={CARD}>
      <div>
        <h2 id={`${id}-title`} className={CARD_TITLE}>
          Privacidade neste navegador
        </h2>
        <p className={SUBTITLE}>
          Valem só para este navegador e para a sua conta. Em computador de uso comum, vale ligar as
          duas.
        </p>
      </div>
      <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm">
        <input
          type="checkbox"
          checked={hide}
          onChange={(event) => {
            saveHideOnOpen(email, event.target.checked);
            setHide(event.target.checked);
          }}
          className="accent-brand size-4 shrink-0"
        />
        <span>
          <span className="block font-medium">Abrir sempre com os valores ocultos</span>
          <span className="text-muted block text-xs">
            O olho no topo mostra os valores quando você quiser.
          </span>
        </span>
      </label>
      <div className="flex flex-col gap-1.5">
        <label htmlFor={`${id}-idle`} className="text-sm font-medium">
          Sair sozinho depois de ficar parado
        </label>
        <select
          id={`${id}-idle`}
          aria-describedby={`${id}-idle-hint`}
          value={idle}
          onChange={(event) => {
            const minutes = Number(event.target.value) as IdleMinutes;
            saveIdleMinutes(email, minutes);
            // O uso de agora conta: outra aba aberta não encerra a sessão logo em seguida.
            writeSharedActivity(Date.now());
            setIdle(minutes);
          }}
          className={`${FIELD} sm:max-w-xs`}
        >
          {IDLE_CHOICES.map((minutes) => (
            <option key={minutes} value={minutes}>
              {IDLE_LABEL[minutes]}
            </option>
          ))}
        </select>
        <p id={`${id}-idle-hint`} className="text-muted text-xs">
          {idle === 0
            ? "A sessão continua aberta até você sair ou ela vencer (14 dias sem uso)."
            : "Passado o tempo sem mexer no app, a sessão é encerrada e pede a senha de novo."}
        </p>
      </div>
    </section>
  );
}
