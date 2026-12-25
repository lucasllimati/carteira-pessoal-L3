"use client";

import { type ReactNode, useId } from "react";

import { LABEL } from "./ui";

/** Rótulo, campo e o erro do próprio campo, ligados para o leitor de tela. */
export function SimulatorField({
  label,
  error,
  children,
}: {
  label: string;
  error?: string;
  children: (a11y: { "aria-invalid"?: true; "aria-describedby"?: string }) => ReactNode;
}) {
  const id = useId();
  return (
    <label className={LABEL}>
      {label}
      {children(error ? { "aria-invalid": true, "aria-describedby": id } : {})}
      {error && (
        <span id={id} className="text-loss text-xs">
          {error}
        </span>
      )}
    </label>
  );
}
