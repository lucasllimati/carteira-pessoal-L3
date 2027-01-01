/**
 * A lista única de navegação: barra lateral, "Mais" do celular, "Ir para…" (Ctrl/⌘ + K),
 * título do cabeçalho e as abas no topo das telas agrupadas saem daqui.
 */
import {
  AccountIcon,
  AnalysisIcon,
  BudgetIcon,
  CalendarIcon,
  EntriesIcon,
  FixedIncomeIcon,
  GlossaryIcon,
  ImportIcon,
  IncomeIcon,
  MonthCloseIcon,
  MoreIcon,
  OverviewIcon,
  PendingIcon,
  PositionsIcon,
  ShieldIcon,
  TargetIcon,
  TaxIcon,
  TrashIcon,
  WalletIcon,
} from "./icons";

export type NavItem = {
  href: string;
  label: string;
  /** Título da tela no cabeçalho e no "Ir para…", quando o item do menu tem outro nome. */
  title?: string;
  /** Uma linha do que tem lá dentro, para a lista do "Mais" no celular. */
  hint?: string;
  /** Telas filhas que acendem este item (elas aparecem como abas no topo). */
  also?: readonly string[];
  Icon: (props: { className?: string }) => React.ReactNode;
};

export type Tab = { href: string; label: string };

export const OVERVIEW: NavItem = { href: "/", label: "Visão geral", Icon: OverviewIcon };
export const POSITIONS: NavItem = {
  href: "/carteira",
  label: "Posições",
  hint: "Ativos, exterior, número mágico, comunicados e cadastro",
  also: ["/exterior", "/metas", "/comunicados", "/cadastro"],
  Icon: PositionsIcon,
};
export const FINANCES: NavItem = {
  href: "/financas",
  label: "Finanças",
  hint: "Contas, cartões e gastos",
  Icon: BudgetIcon,
};
export const PORTFOLIOS: NavItem = {
  href: "/carteiras",
  label: "Carteiras e família",
  hint: "Outras carteiras e compartilhar com a família",
  also: ["/familia"],
  Icon: WalletIcon,
};
export const GLOSSARY: NavItem = {
  href: "/glossario",
  label: "Glossário",
  hint: "O que cada termo quer dizer",
  Icon: GlossaryIcon,
};
export const TRASH: NavItem = {
  href: "/lixeira",
  label: "Lixeira",
  hint: "O que você apagou nos últimos 30 dias",
  Icon: TrashIcon,
};
export const MORE: NavItem = { href: "/mais", label: "Mais", Icon: MoreIcon };
export const ACCOUNT: NavItem = {
  href: "/conta",
  label: "Conta e privacidade",
  Icon: AccountIcon,
};

/** Só no menu de quem administra (`account.admin`); para os outros a tela nem existe. */
export const ADMIN: NavItem = {
  href: "/administracao",
  label: "Administração",
  hint: "Pessoas, convites, backup e saúde do servidor",
  Icon: ShieldIcon,
};

/**
 * Grupos da barra lateral pelo que a pessoa procura: os investimentos e o dinheiro do dia a
 * dia. Telas irmãs viram abas de um item só (Reserva dentro de Renda fixa, Aluguel dentro de
 * Proventos…), para o menu caber sem rolar. Carteiras, glossário, lixeira e conta ficam no menu do avatar.
 */
export const GROUPS: { label: string | null; items: NavItem[] }[] = [
  { label: null, items: [OVERVIEW] },
  {
    label: "Investimentos",
    items: [
      POSITIONS,
      {
        href: "/renda-fixa",
        label: "Renda fixa e reserva",
        hint: "Tesouro, CDB, cripto, saldos e a reserva de emergência",
        also: ["/reserva"],
        Icon: FixedIncomeIcon,
      },
      {
        href: "/proventos",
        label: "Proventos",
        hint: "Dividendos, JCP, rendimentos e aluguel de ações",
        also: ["/aluguel"],
        Icon: IncomeIcon,
      },
      {
        href: "/analise",
        label: "Análise",
        hint: "Oportunidades, riscos e rentabilidade",
        Icon: AnalysisIcon,
      },
      {
        href: "/lancamentos",
        label: "Compras e vendas",
        hint: "Extrato de operações e o diário de decisões",
        also: ["/decisoes"],
        Icon: EntriesIcon,
      },
      {
        href: "/importar",
        label: "Importar",
        title: "Importar investimentos",
        hint: "Excel da B3, nota de corretagem ou planilha",
        Icon: ImportIcon,
      },
      {
        href: "/imposto",
        label: "Imposto de renda",
        hint: "DARF do mês e declaração anual",
        Icon: TaxIcon,
      },
    ],
  },
  {
    label: "Dia a dia",
    items: [
      FINANCES,
      {
        href: "/patrimonio",
        label: "Patrimônio",
        hint: "Patrimônio líquido, objetivos e inflação",
        also: ["/objetivos", "/inflacao"],
        Icon: TargetIcon,
      },
      {
        href: "/pendencias",
        label: "Pendências",
        hint: "Tudo o que espera uma resposta sua",
        also: ["/em-dia"],
        Icon: PendingIcon,
      },
      {
        href: "/agenda",
        label: "Agenda",
        hint: "Vencimentos e proventos a receber",
        Icon: CalendarIcon,
      },
      {
        href: "/fechamento",
        label: "Resumos",
        title: "Fechamento do mês",
        hint: "O fechamento do mês, a semana, o trimestre e o ano",
        also: ["/resumo", "/revisao", "/relatorio-anual"],
        Icon: MonthCloseIcon,
      },
    ],
  },
];

/** O menu de quem escolheu "só gastos": sem os investimentos nem a Visão geral deles. */
export const SPENDING_GROUPS = GROUPS.filter((group) => group.label === "Dia a dia");

/** Abas no topo das telas agrupadas; a primeira é a tela do item do menu. */
export const SECTIONS: readonly (readonly Tab[])[] = [
  [
    { href: "/carteira", label: "Ativos" },
    { href: "/exterior", label: "Exterior e dólar" },
    { href: "/metas", label: "Número mágico" },
    { href: "/comunicados", label: "Comunicados" },
    { href: "/cadastro", label: "Cadastro dos ativos" },
  ],
  [
    { href: "/analise", label: "Desempenho" },
    { href: "/analise/oportunidades", label: "Oportunidades" },
    { href: "/analise/acoes", label: "Ações" },
    { href: "/analise/fiis", label: "FIIs" },
    { href: "/analise/grafico", label: "Gráfico" },
    { href: "/analise/comparar", label: "Comparar" },
    { href: "/analise/risco", label: "Risco" },
    { href: "/analise/simulador", label: "Simulador" },
  ],
  [
    { href: "/renda-fixa", label: "Renda fixa e outros" },
    { href: "/renda-fixa/comparador", label: "Comparador" },
    { href: "/renda-fixa/tesouro", label: "Tesouro" },
    { href: "/reserva", label: "Reserva de emergência" },
  ],
  [
    { href: "/proventos", label: "Proventos" },
    { href: "/aluguel", label: "Aluguel de ações" },
  ],
  [
    { href: "/lancamentos", label: "Compras e vendas" },
    { href: "/decisoes", label: "Diário de decisões" },
    { href: "/importar", label: "Importar investimentos" },
  ],
  [
    { href: "/patrimonio", label: "Patrimônio" },
    { href: "/objetivos", label: "Objetivos" },
    { href: "/inflacao", label: "Inflação" },
  ],
  [
    { href: "/fechamento", label: "Fechamento do mês" },
    { href: "/resumo", label: "Resumo da semana" },
    { href: "/revisao", label: "Revisão do trimestre" },
    { href: "/relatorio-anual", label: "Relatório anual" },
  ],
  [
    { href: "/pendencias", label: "Pendências" },
    { href: "/em-dia", label: "Tudo em dia?" },
  ],
  [
    { href: "/carteiras", label: "Carteiras" },
    { href: "/familia", label: "Família" },
  ],
];

/** Abas que o modo Essencial tira do topo (Conta → Este aparelho). "Ir para…" acha todas. */
export const ADVANCED: ReadonlySet<string> = new Set([
  "/metas",
  "/cadastro",
  "/analise/acoes",
  "/analise/fiis",
  "/analise/grafico",
  "/analise/comparar",
  "/analise/simulador",
  "/renda-fixa/comparador",
  "/renda-fixa/tesouro",
  "/aluguel",
  "/resumo",
  "/revisao",
]);

const MENU: NavItem[] = [
  ...GROUPS.flatMap((group) => group.items),
  PORTFOLIOS,
  GLOSSARY,
  TRASH,
  MORE,
  ACCOUNT,
];

/** Toda tela com nome: título do cabeçalho e a busca "Ir para…" (que acha as abas também). */
export const DESTINATIONS: readonly Tab[] = [
  ...MENU.map(({ href, label, title }) => ({ href, label: title ?? label })),
  ...SECTIONS.flat().filter((tab) => !MENU.some((item) => item.href === tab.href)),
];

// Celular: Início, Finanças, + (adicionar), Posições e Mais. Pelos itens, não pela posição na
// lista (que muda quando entra uma tela nova).
export const MOBILE_LEFT: NavItem[] = [OVERVIEW, FINANCES];
export const MOBILE_RIGHT: NavItem[] = [POSITIONS, MORE];

/** Os itens da barra do celular (sem o "+" do meio): Finanças, Patrimônio, Agenda e Mais. */
export function mobileBar(onlySpending: boolean): { left: NavItem[]; right: NavItem[] } {
  if (!onlySpending) return { left: MOBILE_LEFT, right: MOBILE_RIGHT };
  const daily = SPENDING_GROUPS.flatMap((group) => group.items);
  const pick = (href: string) => daily.filter((item) => item.href === href);
  return { left: [FINANCES, ...pick("/patrimonio")], right: [...pick("/agenda"), MORE] };
}
