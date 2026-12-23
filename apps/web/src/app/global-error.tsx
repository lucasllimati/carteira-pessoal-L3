"use client";

import { ErrorPanel } from "@/components/error-panel";
import { errorReference } from "@/lib/error-page";

import "./globals.css";

/**
 * Último recurso: o erro aconteceu na própria moldura (layout), então esta tela troca a
 * página inteira e precisa trazer o seu `<html>` e `<body>`.
 */
export default function GlobalError({ error, retry }: { error: unknown; retry: () => void }) {
  return (
    <html lang="pt-BR">
      <body className="min-h-full p-4 font-sans sm:p-8">
        <ErrorPanel reference={errorReference(error)} onRetry={retry} />
      </body>
    </html>
  );
}
