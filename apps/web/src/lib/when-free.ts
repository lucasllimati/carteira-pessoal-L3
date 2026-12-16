/**
 * As leituras pesadas da API atendem uma por pessoa de cada vez (429, ou 503 com o servidor cheio): ao trocar de tela
 * ou de moeda depressa, a anterior ainda está rodando. Espera um pouco e tenta de novo.
 * Só leituras passam por aqui.
 */
import { ApiError } from "./api";

const ATTEMPTS = 4;
const WAIT_MS = 500;

const isBusy = (error: unknown) =>
  error instanceof ApiError && (error.status === 429 || error.status === 503);

export async function whenFree<T>(read: () => Promise<T>, waitMs = WAIT_MS): Promise<T> {
  for (let attempt = 1; ; attempt += 1) {
    try {
      return await read();
    } catch (error) {
      if (!isBusy(error) || attempt === ATTEMPTS) throw error;
      await new Promise((resolve) => setTimeout(resolve, attempt * waitMs));
    }
  }
}
