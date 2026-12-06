/** Busca "Ir para...": filtra as telas pelo nome, sem acento nem maiúsculas. */
export type Destination = { href: string; label: string };

function fold(text: string): string {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

/** Quem começa com o texto vem antes de quem só o contém; texto vazio devolve tudo. */
export function filterDestinations(items: Destination[], query: string): Destination[] {
  const needle = fold(query);
  if (needle === "") return items;
  const starts: Destination[] = [];
  const contains: Destination[] = [];
  for (const item of items) {
    const name = fold(item.label);
    if (name.startsWith(needle) || name.split(/\s+/).some((word) => word.startsWith(needle)))
      starts.push(item);
    else if (name.includes(needle)) contains.push(item);
  }
  return [...starts, ...contains];
}
