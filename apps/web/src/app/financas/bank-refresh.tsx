"use client";

import { useEffect, useRef, useState } from "react";

import { NOTICE, ROW_ACTION } from "@/components/ui";
import * as api from "@/lib/api";
import { syncedText } from "@/lib/banks";

/**
 * Ao abrir Finanças, traz o que é novo das contas ligadas ao Open Finance (se a última leitura
 * tem mais de 12 horas). Desligado ou em dia: não pede nada e não mostra nada.
 */
export function BankRefresh({
  onChanged,
  onOpen,
}: {
  onChanged: () => Promise<void>;
  onOpen: () => void;
}) {
  const [said, setSaid] = useState<{ text: string; problem: boolean } | null>(null);
  const started = useRef(false);
  const changed = useRef(onChanged);
  useEffect(() => {
    changed.current = onChanged;
  }, [onChanged]);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void (async () => {
      try {
        const { links } = await api.getBanks();
        const read = links.some((link) => link.due) ? await api.syncBanks(true) : [];
        const stuck = (read.length > 0 ? read : links).find((item) => item.status === "renew");
        if (stuck) {
          setSaid({ text: `${stuck.bank} parou de atualizar: renove a ligação.`, problem: true });
        } else if (read.some((item) => item.inserted > 0)) {
          setSaid({ text: `Do banco: ${syncedText(read)}`, problem: false });
        }
        if (read.some((item) => item.inserted > 0)) await changed.current();
      } catch {
        // Sem resposta agora: a tela segue com o que já tem, e a próxima abertura tenta de novo.
      }
    })();
  }, []);

  return (
    <div role="status" className="empty:hidden">
      {said && (
        <div className={`${NOTICE} flex flex-wrap items-center justify-between gap-3`}>
          <p>{said.text}</p>
          {said.problem && (
            <button type="button" onClick={onOpen} className={ROW_ACTION}>
              Ver em Bancos
            </button>
          )}
        </div>
      )}
    </div>
  );
}
