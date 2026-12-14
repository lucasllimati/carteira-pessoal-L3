/**
 * Primeiros passos da carteira (plano 2026-12-11, seção 8): o caminho para quem não é
 * técnico, na ordem em que um destrava o outro. Trazer da B3 já está feito quando o cartão
 * aparece (só aparece com posições); conferir é a pessoa quem diz.
 */
export type PortfolioStep = {
  id: "import" | "check" | "goals" | "quotes";
  title: string;
  hint: string;
  /** Para onde o "Ir para" leva; as cotações se ligam no próprio cartão. */
  href: string | null;
  done: boolean;
};

export function portfolioFirstSteps(state: {
  checked: boolean;
  goals: boolean;
  quotes: boolean;
}): PortfolioStep[] {
  return [
    {
      id: "import",
      title: "Trazer os investimentos da B3",
      hint: "Importe o Excel de Negociação da Área do Investidor ou as notas de corretagem.",
      href: "/importar",
      done: true,
    },
    {
      id: "check",
      title: "Conferir as posições",
      hint: "Compare quantidade e preço médio com o extrato da corretora; as pendências aparecem em Posições.",
      href: "/carteira",
      done: state.checked,
    },
    {
      id: "goals",
      title: "Definir uma meta",
      hint: "Quanto quer juntar, ou de renda por mês, e até quando.",
      href: "/patrimonio",
      done: state.goals,
    },
    {
      id: "quotes",
      title: "Ligar as cotações",
      hint: "Para ver o valor de mercado e as oportunidades. Só os códigos dos ativos vão para o Yahoo Finance; quantidades e valores ficam aqui.",
      href: null,
      done: state.quotes,
    },
  ];
}
