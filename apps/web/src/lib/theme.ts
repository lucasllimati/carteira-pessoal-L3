/**
 * Aparência (plano 2026-11-28-appearance-and-round): o tema é uma preferência de
 * interface do navegador (`localStorage`, sempre em try/catch), nunca dado da conta.
 * O automático segue o sistema (Mata claro ou escuro); os outros fixam a base.
 */

export const THEME_KEY = "carteira:theme";

export const THEMES = [
  { id: "auto", label: "Automático", hint: "Mata, claro ou escuro como o sistema" },
  { id: "mata-claro", label: "Mata claro", hint: "Verde-mata com fundo claro" },
  { id: "mata-escuro", label: "Mata escuro", hint: "Verde-mata com fundo escuro" },
  { id: "branco", label: "Branco", hint: "Neutro e claro; só os dados têm cor" },
  { id: "preto", label: "Preto", hint: "Preto puro, bom em tela OLED; só os dados têm cor" },
] as const;

export type ThemeId = (typeof THEMES)[number]["id"];

const IDS: readonly string[] = THEMES.map((theme) => theme.id);
const DARK: readonly ThemeId[] = ["mata-escuro", "preto"];

/** O mínimo do `<html>` que o tema usa (permite testar sem DOM). */
export type ThemeRoot = {
  setAttribute(name: string, value: string): void;
  removeAttribute(name: string): void;
  style: { colorScheme: string };
};

function isTheme(value: unknown): value is ThemeId {
  return typeof value === "string" && IDS.includes(value);
}

export function readTheme(storage: Storage | undefined = globalThis.localStorage): ThemeId {
  try {
    const saved = storage?.getItem(THEME_KEY);
    return isTheme(saved) ? saved : "auto";
  } catch {
    return "auto"; // navegação privada ou armazenamento bloqueado
  }
}

export function saveTheme(id: ThemeId, storage: Storage | undefined = globalThis.localStorage) {
  try {
    if (id === "auto") storage?.removeItem(THEME_KEY);
    else storage?.setItem(THEME_KEY, id);
  } catch {
    // sem armazenamento: o tema vale só nesta visita
  }
}

export function applyTheme(id: ThemeId, root: ThemeRoot) {
  if (id === "auto") {
    root.removeAttribute("data-theme");
    root.style.colorScheme = "light dark";
    return;
  }
  root.setAttribute("data-theme", id);
  root.style.colorScheme = DARK.includes(id) ? "dark" : "light";
}

export function nextTheme(id: ThemeId): ThemeId {
  const index = IDS.indexOf(id);
  return THEMES[(index + 1) % THEMES.length].id;
}

/**
 * Roda no `<head>`, antes da pintura, para a página não piscar no tema errado. Só aceita
 * um dos ids conhecidos (nada do armazenamento vira HTML ou código).
 */
export const THEME_BOOT_SCRIPT = `(function(){try{var t=localStorage.getItem(${JSON.stringify(
  THEME_KEY,
)});var ok=${JSON.stringify(IDS.filter((id) => id !== "auto"))};if(ok.indexOf(t)<0)return;var r=document.documentElement;r.setAttribute("data-theme",t);r.style.colorScheme=${JSON.stringify(
  DARK,
)}.indexOf(t)<0?"light":"dark";}catch(e){}})();`;

/** Avisa os componentes desta aba que o tema mudou (o `storage` avisa as outras abas). */
export const THEME_EVENT = "carteira:theme-changed";

/** Troca o tema agora: salva, aplica no `<html>` e avisa quem mostra o tema atual. */
export function setTheme(id: ThemeId) {
  saveTheme(id);
  applyTheme(id, document.documentElement);
  window.dispatchEvent(new CustomEvent(THEME_EVENT, { detail: id }));
}
