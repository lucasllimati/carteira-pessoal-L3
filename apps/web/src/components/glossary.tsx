import { GLOSSARY } from "@/lib/glossary";

/** O que cada termo da tela quer dizer, recolhido para não pesar. */
export function Glossary() {
  return (
    <details className="bg-surface rounded-2xl p-5 sm:p-6">
      <summary className="text-brand cursor-pointer text-sm font-medium">
        O que significam estes termos?
      </summary>
      <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
        {GLOSSARY.map((item) => (
          <div key={item.term}>
            <dt className="font-semibold">{item.term}</dt>
            <dd className="text-muted">{item.meaning}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
