import type { ReactNode } from "react";

/** A ajuda longa de um cartão, recolhida: a frase curta fica à vista, a conta, a um toque. */
export function HowItWorks({ children }: { children: ReactNode }) {
  return (
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">Como é calculado</summary>
      <div className="text-muted mt-2 max-w-prose">{children}</div>
    </details>
  );
}
