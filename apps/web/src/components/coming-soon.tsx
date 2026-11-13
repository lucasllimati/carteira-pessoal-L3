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
      <span className="border-line text-muted rounded-full border px-2.5 py-1 text-xs">
        Em breve
      </span>
      <h1 className="mt-4 text-2xl font-semibold tracking-tight">{title}</h1>
      <p className="text-muted mt-2">{summary}</p>
      <ul className="mt-6 flex flex-col gap-2">
        {features.map((feature) => (
          <li key={feature} className="bg-surface flex gap-3 rounded-lg px-4 py-3 text-sm">
            <span aria-hidden="true" className="bg-brass mt-1.5 size-1.5 shrink-0 rounded-full" />
            {feature}
          </li>
        ))}
      </ul>
      <p className="text-muted mt-6 text-sm">{requirement}</p>
      <Link href="/" className="text-petrol mt-4 inline-block text-sm font-medium hover:underline">
        Voltar para a visão geral
      </Link>
    </section>
  );
}
