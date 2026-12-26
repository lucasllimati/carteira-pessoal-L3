/**
 * Termos do app em palavras simples: a lista recolhida da Visão geral (na ordem da tela,
 * depois os de outras telas) e o "?" ao lado de cada termo (`TermHint`).
 */
export const GLOSSARY = [
  {
    term: "Investido hoje",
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
    term: "Ganho",
    meaning:
      "O que o dinheiro rendeu num período: resultado das posições, lucro nas vendas e proventos somados. Dinheiro novo não é ganho: comprar mais não aumenta o ganho.",
  },
  {
    term: "Dinheiro novo",
    meaning:
      "Na análise da bolsa, o que entrou de fora num período: compras menos vendas. O aporte do mês soma também a renda fixa.",
  },
  {
    term: "Rentabilidade",
    meaning:
      "O ganho em porcentagem, medido mês a mês e encadeado, para um aporte grande no meio do caminho não parecer rendimento (rentabilidade ponderada no tempo).",
  },
  {
    term: "Reserva de emergência",
    meaning:
      "O dinheiro separado para imprevistos. Fica fora do investido hoje, mas entra no patrimônio líquido.",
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
    meaning:
      "Dinheiro novo que você coloca nos investimentos, além do que já estava lá. O aporte do mês soma bolsa e renda fixa, menos vendas e resgates, sem a reserva de emergência.",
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
  {
    term: "CDI",
    meaning:
      "A taxa que os bancos usam para emprestar entre si, quase igual à Selic. É a régua da renda fixa: um CDB de 100% do CDI rende o mesmo que ela.",
  },
  {
    term: "IPCA",
    meaning:
      "A inflação oficial do Brasil, medida pelo IBGE. Render acima dele é ganhar poder de compra.",
  },
  {
    term: "DARF",
    meaning:
      "A guia para pagar à Receita o imposto sobre o lucro nas vendas. O app calcula o valor; você paga no app do banco até o último dia útil do mês seguinte ao da venda.",
  },
  {
    term: "IRRF",
    meaning:
      "Imposto retido na fonte: o que a corretora ou a empresa já descontou antes de o dinheiro chegar. Na venda de ações ele é pequeno e abate do DARF.",
  },
  {
    term: "IRPF",
    meaning:
      "A declaração anual do imposto de renda. O app monta Bens e Direitos e os rendimentos para você copiar no programa da Receita.",
  },
  {
    term: "JCP",
    meaning:
      "Juros sobre capital próprio: um jeito de a empresa dividir o lucro, como o dividendo, mas que já chega com imposto descontado.",
  },
  {
    term: "Data com",
    meaning:
      "O último dia em que é preciso ter o ativo para receber o provento anunciado. Quem compra depois dela não recebe aquele pagamento.",
  },
  {
    term: "Dividend yield (DY)",
    meaning:
      "Quanto o ativo pagou de proventos nos últimos 12 meses dividido pelo preço de hoje. Mostra a renda em relação ao que ele vale agora.",
  },
  {
    term: "Yield on cost (YoC)",
    meaning:
      "Os proventos dos últimos 12 meses divididos pelo que você pagou (o preço médio), e não pelo preço de hoje.",
  },
  {
    term: "P/L",
    meaning:
      "O preço da ação dividido pelo lucro de 12 meses por ação: quantos anos desse lucro o preço paga. Com prejuízo, não existe.",
  },
  {
    term: "P/VP",
    meaning:
      "O preço dividido pelo patrimônio por ação ou por cota. Em 1, você paga o que está no balanço; abaixo de 1, menos do que isso.",
  },
  {
    term: "FII",
    meaning:
      "Fundo imobiliário: cotas negociadas na bolsa de um fundo que tem imóveis ou títulos do setor e reparte os aluguéis, em geral todo mês.",
  },
  {
    term: "ETF",
    meaning:
      "Fundo de índice: uma cota negociada na bolsa que segue um índice, como o Ibovespa ou o S&P 500, sem precisar comprar ação por ação.",
  },
  {
    term: "BDR",
    meaning:
      "Recibo negociado na B3 que representa ações de empresas de fora, como Apple ou Microsoft, em reais.",
  },
  {
    term: "Número mágico",
    meaning:
      "Quantas cotas de um ativo você precisa ter para o rendimento delas comprar mais uma cota, pelo que já foi pago.",
  },
  {
    term: "Método Bazin",
    meaning:
      "Uma forma de chegar ao preço teto: os proventos de 12 meses por ação divididos pelo rendimento mínimo que você quer (6% ao ano no método original).",
  },
  {
    term: "Ano-calendário",
    meaning:
      "O ano em que as coisas aconteceram. A declaração é entregue no ano seguinte: o que houve em 2026 é declarado em 2027.",
  },
  {
    term: "Bens e Direitos",
    meaning:
      "A ficha da declaração com o que você tinha em 31 de dezembro. Investimento da bolsa entra pelo custo, não pelo preço do dia.",
  },
] as const satisfies readonly { term: string; meaning: string }[];

export type GlossaryTerm = (typeof GLOSSARY)[number]["term"];

/** O significado de um termo (o tipo garante que ele existe na lista). */
export function glossaryMeaning(term: GlossaryTerm): string {
  return GLOSSARY.find((item) => item.term === term)?.meaning ?? "";
}
