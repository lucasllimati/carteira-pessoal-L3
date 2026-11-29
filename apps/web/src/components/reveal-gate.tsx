"use client";

import { useState } from "react";

import { PRIMARY } from "./trade-form";

/**
 * Com "ocultar valores" ligado, editar mostraria os valores no formulário: antes, a
 * pessoa confirma que quer vê-los (como o DARF na aba Imposto).
 */
export function RevealGate({ hidden, children }: { hidden: boolean; children: React.ReactNode }) {
  const [shown, setShown] = useState(false);
  if (!hidden || shown) return <>{children}</>;
  return (
    <div className="flex flex-col gap-3">
      <p className="text-muted text-sm">
        Os valores estão ocultos. Para editar, eles aparecem no formulário.
      </p>
      <button type="button" onClick={() => setShown(true)} className={`${PRIMARY} self-start`}>
        Mostrar valores e editar
      </button>
    </div>
  );
}
