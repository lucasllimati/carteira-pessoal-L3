/**
 * Aparência (plano 2026-11-28-appearance-and-round): o tema é uma preferência de
 * interface do navegador (`localStorage`, sempre em try/catch, inclusive a leitura do
 * próprio `localStorage`, que lança com cookies bloqueados), nunca dado da conta.
 * O automático segue o sistema (Mata claro ou escuro); os outros fixam a base. O
 * `color-scheme` (barras de rolagem, campos) vem do CSS, pelo `data-theme`.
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

/**
 * Fundo (`--bg` de globals.css) do tema automático, claro e escuro, para o que fica fora
 * do CSS: a cor da barra do navegador (`themeColor`) e o manifest do app instalado.
 */
export const APP_BACKGROUND = { light: "#f1f3ef", dark: "#0b130f" } as const;

const IDS: readonly string[] = THEMES.map((theme) => theme.id);

/** O mínimo do `<html>` que o tema usa (permite testar sem DOM). */
export type ThemeRoot = {
  setAttribute(name: string, value: string): void;
  removeAttribute(name: string): void;
};

function isTheme(value: unknown): value is ThemeId {
  return typeof value === "string" && IDS.includes(value);
}

export function readTheme(storage?: Storage): ThemeId {
  try {
    const saved = (storage ?? globalThis.localStorage)?.getItem(THEME_KEY);
    return isTheme(saved) ? saved : "auto";
  } catch {
    return "auto"; // navegação privada ou armazenamento bloqueado
  }
}

export function saveTheme(id: ThemeId, storage?: Storage) {
  try {
    const target = storage ?? globalThis.localStorage;
    if (id === "auto") target?.removeItem(THEME_KEY);
    else target?.setItem(THEME_KEY, id);
  } catch {
    // sem armazenamento: o tema vale só nesta visita
  }
}

export function applyTheme(id: ThemeId, root: ThemeRoot) {
  if (id === "auto") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", id);
}

export function themeLabel(id: ThemeId): string {
  return THEMES.find((theme) => theme.id === id)?.label ?? "Automático";
}

export function nextTheme(id: ThemeId): ThemeId {
  const index = IDS.indexOf(id);
  return THEMES[(index + 1) % THEMES.length].id;
}

/*
 * O tema em uso fica em memória (não depende do armazenamento: bloqueado, a tela não
 * mente) e avisa quem acompanha (`useSyncExternalStore` em `theme-picker.tsx`).
 */
let current: ThemeId | null = null;
const listeners = new Set<() => void>();
let watchingOtherTabs = false;

export function currentTheme(): ThemeId {
  current ??= readTheme();
  return current;
}

function notify() {
  listeners.forEach((listener) => listener());
}

function onStorage(event: { key: string | null }) {
  if (event.key !== THEME_KEY && event.key !== null) return;
  current = readTheme();
  applyTheme(current, document.documentElement);
  notify();
}

export function subscribeTheme(listener: () => void): () => void {
  listeners.add(listener);
  if (!watchingOtherTabs) {
    window.addEventListener("storage", onStorage);
    watchingOtherTabs = true;
  }
  return () => listeners.delete(listener);
}

/** Troca o tema agora: guarda em memória, salva, aplica no `<html>` e avisa. */
export function setTheme(id: ThemeId) {
  current = id;
  saveTheme(id);
  applyTheme(id, document.documentElement);
  notify();
}

/** Só para os testes: esquece o tema em memória e os ouvintes. */
export function resetThemeForTests() {
  current = null;
  listeners.clear();
  watchingOtherTabs = false;
}

/**
 * Roda no `<head>`, antes da pintura, para a página não piscar no tema errado, e
 * acompanha a troca feita em outra aba em qualquer tela. Só aceita um dos ids
 * conhecidos (nada do armazenamento vira HTML ou código). Com a CSP por nonce ou hash,
 * este script precisa do seu hash (threat model).
 */
export const THEME_BOOT_SCRIPT = `(function(){var ok=${JSON.stringify(
  IDS.filter((id) => id !== "auto"),
)};function apply(){var t=null;try{t=localStorage.getItem(${JSON.stringify(
  THEME_KEY,
)});}catch(e){}var r=document.documentElement;if(ok.indexOf(t)<0){r.removeAttribute("data-theme");}else{r.setAttribute("data-theme",t);}}apply();try{window.addEventListener("storage",function(e){if(e.key===${JSON.stringify(
  THEME_KEY,
)}||e.key===null){apply();}});}catch(e){}})();`;
