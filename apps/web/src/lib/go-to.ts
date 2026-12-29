/** Busca "Ir para...": filtra as telas pelo nome, sem acento nem maiúsculas. */
export type Destination = { href: string; label: string };

/** As abas de Finanças que a busca também acha, pelo nome que a pessoa procura. */
export const FINANCE_SHORTCUTS: Destination[] = [
  {
    href: "/financas?aba=conciliar",
    label: "Para resolver: conciliar, reembolsos e caixinhas",
  },
  { href: "/imposto/comprovantes", label: "Comprovantes do ano: saúde, educação e previdência" },
  { href: "/conferir-posicao", label: "Conferir posição com a B3" },
  { href: "/financas/investimentos", label: "Investimentos e banco: provento, aporte e DARF" },
  { href: "/financas/pessoas", label: "Extrato por pessoa: gastou, pagou e falta" },
  { href: "/financas?aba=lembretes", label: "Lembretes: lançamentos para rever" },
  { href: "/financas?aba=rendas", label: "Por renda: o que cada entrada pagou" },
  { href: "/financas?aba=lancamentos", label: "Lançamentos do dia a dia" },
  { href: "/financas?aba=receber", label: "A receber: quem te deve e quando cobrar" },
  { href: "/financas?aba=orcamento", label: "Orçamento" },
  { href: "/financas?aba=cartoes", label: "Cartões e faturas" },
  { href: "/financas?aba=previsao", label: "Previsão da conta" },
  { href: "/financas?aba=dividas", label: "Dívidas" },
  { href: "/financas?aba=tendencias", label: "Tendências dos gastos" },
  { href: "/financas?aba=garantias", label: "Garantias" },
  { href: "/financas?aba=importar", label: "Importar extrato do banco" },
  { href: "/financas?aba=contas", label: "Contas e categorias" },
  { href: "/financas?aba=regras", label: "Regras de categoria" },
];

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
