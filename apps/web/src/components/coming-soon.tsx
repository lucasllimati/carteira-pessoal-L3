import Link from "next/link";

/** Página de módulo planejado: diz o que virá e qual o pré-requisito, sem fingir dados. */
export function ComingSoon({
  title,
  summary,
  features,
  requirement,
}: {
  title: string;
  summary: string;
  features: string[];
  requirement: string;
}) {
  return (
    <section className="max-w-2xl">
      <h1 className="sr-only">{title}</h1>
      <p className="text-accent-ink bg-accent/15 dark:bg-accent/10 inline-block rounded-full px-3 py-1 text-sm font-medium">
        Em breve
      </p>
      <p className="mt-4 text-lg">{summary}</p>
      <ul className="mt-6 flex flex-col gap-2">
        {features.map((feature) => (
          <li key={feature} className="bg-surface flex gap-3 rounded-2xl px-4 py-3 text-sm">
            <span aria-hidden="true" className="bg-accent mt-1.5 size-1.5 shrink-0 rounded-full" />
            {feature}
          </li>
        ))}
      </ul>
      <p className="text-muted mt-6 text-sm">{requirement}</p>
      <Link href="/" className="text-brand mt-4 inline-block text-sm font-medium hover:underline">
        Voltar para a visão geral
      </Link>
    </section>
  );
}
