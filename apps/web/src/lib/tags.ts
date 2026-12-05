/** Etiquetas digitadas separadas por vírgula; a API valida de novo. */
export function parseTags(text: string): string[] {
  const found = new Map<string, string>();
  for (const part of text.split(",")) {
    const tag = part.replace(/\s+/g, " ").trim();
    const key = tag.toLocaleLowerCase("pt-BR");
    if (tag && !found.has(key)) found.set(key, tag);
  }
  return [...found.values()];
}

export function tagError(tags: string[]): string | null {
  if (tags.length > 5) return "Até 5 etiquetas por lançamento.";
  if (tags.some((tag) => tag.length > 24)) return "Cada etiqueta tem até 24 caracteres.";
  return null;
}
