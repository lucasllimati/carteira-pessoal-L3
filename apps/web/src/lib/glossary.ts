/**
 * Termos do app em palavras simples: a lista recolhida da Visão geral (na ordem da tela,
 * depois os de outras telas) e o "?" ao lado de cada termo (`TermHint`).
 */
export const GLOSSARY = [
  {
    term: "Patrimônio estimado",
    meaning:
      "O que você tem investido hoje. Na bolsa vale pela cotação do dia; sem cotação, pelo que você pagou. A reserva de emergência fica de fora.",
  },
  {
    term: "Valor aplicado (custo)",
    meaning: "Quanto você pagou pelo que ainda tem, com as taxas informadas.",
  },
  {
    term: "Preço médio",
    meaning: "O custo dividido pela quantidade: quanto cada cota ou ação lhe custou, na média.",
  },
  {
    term: "Resultado",
    meaning: "A diferença entre o valor de mercado de hoje e o que você pagou, ainda sem vender.",
  },
  {
    term: "Com proventos",
    meaning: "O resultado somado ao que o ativo já pagou de dividendos, rendimentos e JCP.",
  },
  {
    term: "Lucro nas vendas",
    meaning: "O ganho (ou perda) de quem já vendeu, contado pelo preço médio da época.",
  },
  {
    term: "Reserva de emergência",
    meaning:
      "O dinheiro separado para imprevistos. Fica fora do patrimônio estimado (só investimentos), mas entra no patrimônio líquido.",
  },
  {
    term: "Patrimônio líquido",
    meaning:
      "Tudo o que você tem menos o que deve: investimentos, reserva e saldo das contas, menos as faturas de cartão em aberto.",
  },
  {
    term: "Preço teto",
    meaning:
      "O preço máximo que você aceita pagar por um ativo. Acima dele, ele sai do plano de aporte.",
  },
  {
    term: "Aporte",
    meaning: "Dinheiro novo que você coloca nos investimentos, além do que já estava lá.",
  },
  {
    term: "Classe",
    meaning:
      "O tipo de investimento: ações, FIIs, ETFs, BDRs, renda fixa, exterior. As metas de alocação são por classe.",
  },
  {
    term: "Rebalancear",
    meaning:
      "Comprar mais do que ficou abaixo da meta, para a carteira voltar às proporções que você escolheu. Não é ordem de compra: é uma sugestão pelas suas metas.",
  },
  {
    term: "p.p.",
    meaning:
      "Pontos percentuais: a diferença entre duas porcentagens. De 20% para 25% são 5 p.p. a mais.",
  },
  {
    term: "Taxa de poupança",
    meaning:
      "Quanto do que entrou no mês sobrou depois dos gastos. Ganhou R$ 5.000 e gastou R$ 4.000: 20%.",
  },
  {
    term: "PTAX",
    meaning:
      "A cotação oficial do dólar do Banco Central, usada para converter o que está em dólar.",
  },
] as const satisfies readonly { term: string; meaning: string }[];

export type GlossaryTerm = (typeof GLOSSARY)[number]["term"];

/** O significado de um termo (o tipo garante que ele existe na lista). */
export function glossaryMeaning(term: GlossaryTerm): string {
  return GLOSSARY.find((item) => item.term === term)?.meaning ?? "";
}
