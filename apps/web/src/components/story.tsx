/** Frase-resumo no topo da tela: o principal em palavras, antes dos números e gráficos. */
export function Story({ text }: { text: string | null }) {
  if (text === null) return null;
  return <p className="font-display max-w-3xl text-lg leading-snug text-balance">{text}</p>;
}
