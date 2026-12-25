import { GLOSSARY } from "@/lib/glossary";

/** O que cada termo do app quer dizer, em ordem alfabética (tela Glossário). */
export function GlossaryList() {
  const terms = [...GLOSSARY].sort((a, b) => a.term.localeCompare(b.term, "pt-BR"));
  return (
    <dl className="grid gap-x-6 gap-y-4 text-sm sm:grid-cols-2">
      {terms.map((item) => (
        <div key={item.term}>
          <dt className="font-semibold">{item.term}</dt>
          <dd className="text-muted">{item.meaning}</dd>
        </div>
      ))}
    </dl>
  );
}
