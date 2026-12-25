/**
 * Padrão visual único (docs/plans/2026-12-11-padronizacao-e-historia.md, seção 4).
 *
 * Classes prontas para cartões, títulos, números, botões e campos. Uma tela nova
 * importa daqui em vez de redefinir `CARD`, `PRIMARY` etc. à mão: era isso que
 * deixava botões lado a lado com alturas diferentes e cartões com paddings
 * diferentes. Botões e ações têm alvo de 44 px no celular (`min-h-11`).
 */

/** Cartão padrão: sem borda nem sombra, padding que cresce no desktop. */
export const CARD = "bg-surface flex flex-col gap-4 rounded-2xl p-5 sm:p-6";
/** Tile de número dentro de uma faixa de KPIs. */
export const TILE = "bg-surface flex flex-col gap-1 rounded-2xl p-4 sm:p-5";
/** Bloco de apoio dentro de um cartão (aviso, explicação, resumo). */
export const NOTICE = "bg-mist rounded-xl p-3 text-sm";

/** Título de cartão (h2). */
export const CARD_TITLE = "font-display text-lg font-semibold";
/** Título de seção fora de cartão. */
export const SECTION_TITLE = "font-display text-xl font-semibold";
/** Subtítulo/explicação curta logo abaixo do título. */
export const SUBTITLE = "text-muted max-w-prose text-sm";

/** Número principal do cartão (um por cartão). */
export const KPI_1 = "font-display text-3xl font-semibold tabular-nums";
/** Número de tile. */
export const KPI_2 = "font-display text-2xl font-semibold tabular-nums";
/** Número de linha (StatRow, listas). */
export const KPI_3 = "text-lg font-semibold tabular-nums";
/** Rótulo de número (dt). */
export const KPI_LABEL = "text-muted text-sm";

const BUTTON_BASE =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-full px-5 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60 sm:min-h-10";

export const BTN_PRIMARY = `${BUTTON_BASE} bg-brand text-on-brand hover:bg-brand-strong focus-visible:outline-brand`;
export const BTN_SECONDARY = `${BUTTON_BASE} border-line hover:bg-mist focus-visible:outline-brand border`;
/** O botão principal de uma venda: vermelho, para ninguém lançar o lado errado. */
export const BTN_SELL = `${BUTTON_BASE} bg-loss text-on-brand hover:opacity-90 focus-visible:outline-loss`;
/** Âmbar: o convite principal sobre o painel verde (o foco também é âmbar, que aparece nele). */
export const BTN_ACCENT = `${BUTTON_BASE} bg-accent text-on-accent focus-visible:outline-accent`;
/** O botão ao lado do âmbar, no painel verde. */
export const BTN_PANEL = `${BUTTON_BASE} border-panel-line text-on-panel hover:bg-panel-line/40 focus-visible:outline-accent border`;
export const BTN_DANGER = `${BUTTON_BASE} border-loss text-loss hover:bg-loss/10 focus-visible:outline-loss border`;
/** Link de ação no cabeçalho do cartão ("Ver tudo"): alvo de 44 px sem empurrar o título. */
export const BTN_LINK =
  "text-brand focus-visible:outline-brand -my-2 inline-flex min-h-11 items-center text-sm font-medium hover:underline focus-visible:outline-2";
/** Ação pequena de linha (Editar, Excluir) em listas e tabelas. */
export const ROW_ACTION =
  "border-line hover:bg-mist focus-visible:outline-brand inline-flex min-h-11 items-center rounded-full border px-3 text-xs font-semibold focus-visible:outline-2 disabled:opacity-60 sm:min-h-8";
/** Ação de linha só com texto, para linhas com várias ações (Editar, Excluir lado a lado). */
const ROW_TEXT =
  "hover:bg-mist focus-visible:outline-brand inline-flex min-h-11 items-center rounded-full px-3 text-sm font-medium focus-visible:outline-2 disabled:opacity-60 sm:min-h-8";
export const ROW_LINK = `${ROW_TEXT} text-brand`;
export const ROW_QUIET = `${ROW_TEXT} text-muted`;

/** Campo de formulário: 16 px no celular (o iOS não dá zoom), largura decidida pelo formulário. */
export const FIELD_BASE =
  "border-line bg-bg focus-visible:outline-brand rounded-xl border px-3.5 py-2.5 text-base focus-visible:outline-2 sm:text-sm";
export const FIELD = `${FIELD_BASE} w-full`;
export const LABEL = "flex flex-col gap-1.5 text-sm font-medium";

/** Etiqueta que liga e desliga (filtros): o estado vem do `aria-pressed`. */
export const CHIP =
  "border-line hover:border-muted focus-visible:outline-brand aria-pressed:bg-accent aria-pressed:text-on-accent aria-pressed:border-accent min-h-9 rounded-full border px-3 py-1.5 text-sm focus-visible:outline-2";
