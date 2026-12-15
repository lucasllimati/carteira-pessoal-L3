/**
 * Tela inicial: onde o app abre para cada pessoa. É preferência de interface, então fica
 * só neste navegador. Vale na abertura (aba nova ou entrar na conta); depois disso, o
 * menu "Visão geral" abre a Visão geral.
 */
export const START_SCREENS = [
  { href: "/", label: "Visão geral", hint: "Seus investimentos hoje" },
  { href: "/financas", label: "Finanças", hint: "Gastos, contas e cartões" },
  { href: "/patrimonio", label: "Patrimônio", hint: "Tudo o que você tem, e as metas" },
  { href: "/agenda", label: "Agenda", hint: "O que vence e o que cai" },
] as const;

export type StartScreen = (typeof START_SCREENS)[number]["href"];

const CHOICE = "carteira:start-screen";
const OPENED = "carteira:opened";

/** Resumo curto do e-mail (não criptográfico): a chave separa pessoas sem guardar o e-mail. */
export function ownerTag(email: string): string {
  let hash = 5381;
  for (const char of email.toLowerCase()) hash = ((hash * 33) ^ char.charCodeAt(0)) >>> 0;
  return hash.toString(36);
}

/** Com o armazenamento bloqueado (navegação privada), a preferência só não é lembrada. */
function attempt<T>(action: () => T, fallback: T): T {
  try {
    return action();
  } catch {
    return fallback;
  }
}

export function startScreen(email: string): StartScreen {
  const saved = attempt(() => localStorage.getItem(`${CHOICE}:${ownerTag(email)}`), null);
  // Só os endereços da lista: o que está no navegador nunca vira um destino qualquer.
  return START_SCREENS.find((screen) => screen.href === saved)?.href ?? "/";
}

export function saveStartScreen(email: string, screen: StartScreen): void {
  attempt(() => localStorage.setItem(`${CHOICE}:${ownerTag(email)}`, screen), undefined);
}

/** O app já abriu nesta aba: recarregar ou voltar à Visão geral não desvia mais. */
export function markOpened(): void {
  attempt(() => sessionStorage.setItem(OPENED, "1"), undefined);
}

/** Saiu da conta: a próxima entrada é uma abertura de novo. */
export function forgetOpened(): void {
  attempt(() => sessionStorage.removeItem(OPENED), undefined);
}

/** Para onde ir na abertura; `null` quando é para ficar onde está. */
export function openingTarget(email: string, pathname: string): StartScreen | null {
  if (pathname !== "/" || attempt(() => sessionStorage.getItem(OPENED), null) !== null) return null;
  const screen = startScreen(email);
  return screen === "/" ? null : screen;
}
