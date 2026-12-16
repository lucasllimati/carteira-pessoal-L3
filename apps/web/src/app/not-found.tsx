import type { Metadata } from "next";
import Link from "next/link";
import { BTN_PRIMARY } from "@/components/ui";

export const metadata: Metadata = { title: "Página não encontrada" };

/** Endereço inexistente: explica e leva de volta, dentro da moldura do app. */
export default function NotFound() {
  return (
    <section className="bg-surface max-w-xl rounded-2xl p-6 sm:p-8">
      <h1 className="font-display text-2xl font-semibold">Página não encontrada</h1>
      <p className="text-muted mt-2">
        O endereço pode ter mudado ou ter sido digitado errado. Seus dados continuam onde estavam.
      </p>
      <Link href="/" className={`${BTN_PRIMARY} mt-6`}>
        Voltar para a visão geral
      </Link>
    </section>
  );
}
