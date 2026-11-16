import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Página não encontrada" };

/** Endereço inexistente: explica e leva de volta, dentro da moldura do app. */
export default function NotFound() {
  return (
    <section className="bg-surface max-w-xl rounded-2xl p-6 sm:p-8">
      <h1 className="font-display text-2xl font-semibold">Página não encontrada</h1>
      <p className="text-muted mt-2">
        O endereço pode ter mudado ou ter sido digitado errado. Seus dados continuam onde estavam.
      </p>
      <Link
        href="/"
        className="bg-brand text-on-brand hover:bg-brand-strong focus-visible:outline-brand mt-6 inline-flex rounded-full px-4 py-2 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2"
      >
        Voltar para a visão geral
      </Link>
    </section>
  );
}
