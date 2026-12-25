/**
 * Escolhas de interface guardadas neste navegador, uma por pessoa (`ownerTag` na chave):
 * outra pessoa que entre aqui não vê nem muda. Nada financeiro. Com o armazenamento
 * bloqueado, a escolha só não é lembrada.
 */
import { ownerTag } from "./start-screen";

export function readOwn(key: string, email: string): string | null {
  try {
    return localStorage.getItem(`${key}:${ownerTag(email)}`);
  } catch {
    return null;
  }
}

export function writeOwn(key: string, email: string, value: string | null): void {
  try {
    const name = `${key}:${ownerTag(email)}`;
    if (value === null) localStorage.removeItem(name);
    else localStorage.setItem(name, value);
  } catch {
    // armazenamento bloqueado: vale só enquanto a tela está aberta
  }
}
