/** Frase-resumo no topo da tela: o principal em palavras, antes dos números e gráficos. */
export function Story({ text }: { text: string | null }) {
  if (text === null) return null;
  return <p className="font-display text-lg leading-snug text-pretty">{text}</p>;
}
