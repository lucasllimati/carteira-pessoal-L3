/** O que toda chamada usa: erros, tempo, leitura da resposta e a carteira ativa. */
import {
  getActivePortfolio,
  PORTFOLIO_HEADER,
  PORTFOLIO_NOT_FOUND_CODE,
  resetActivePortfolio,
} from "../active-portfolio";

/** Erro da API; `code` é um identificador estável quando a tela precisa reagir (ex.: `challenge_expired`). */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly code: string | null = null,
    readonly status: number | null = null,
  ) {
    super(message);
  }
}

/** Sessão ausente ou expirada: a interface mostra a tela de login. */
export class UnauthorizedError extends ApiError {}

/** API fora do ar ou inalcançável: a interface avisa e tenta de novo, sem apagar dados. */
export class ServiceUnavailableError extends ApiError {
  constructor() {
    super("Servidor indisponível no momento. Seus dados continuam salvos.");
  }
}

const GATEWAY_STATUSES = new Set([500, 502, 503, 504]);

const PORTFOLIO_GONE =
  "A carteira escolhida não existe mais. Voltamos para a carteira principal: confira e tente de novo.";

/**
 * Chama a API e traduz os erros; devolve a resposta bruta (JSON ou arquivo).
 *
 * Manda a carteira ativa no header (ADR 0009). Se ela sumiu (apagada noutra aba), volta
 * para a principal e avisa o app; uma leitura é repetida uma vez, uma gravação não (ela
 * iria para a principal sem a pessoa querer).
 */
export async function send(
  path: string,
  init: RequestInit = {},
  retried = false,
): Promise<Response> {
  const headers = new Headers(init.headers);
  // Header próprio: força preflight em chamadas de outros sites (anti-CSRF).
  headers.set("X-Carteira-Client", "web");
  const portfolio = getActivePortfolio();
  if (portfolio !== null) headers.set(PORTFOLIO_HEADER, portfolio);
  let response: Response;
  try {
    response = await fetch(`/api${path}`, { ...init, headers, credentials: "same-origin" });
  } catch {
    throw new ServiceUnavailableError();
  }
  if (!response.ok) {
    const { detail, code } = await apiDetail(response);
    if (response.status === 404 && code === PORTFOLIO_NOT_FOUND_CODE && portfolio !== null) {
      resetActivePortfolio();
      const reading = (init.method ?? "GET").toUpperCase() === "GET";
      if (reading && !retried) return send(path, init, true);
      throw new ApiError(PORTFOLIO_GONE, "portfolio_gone");
    }
    const message = detail ?? `Não foi possível concluir (erro ${response.status}).`;
    if (response.status === 401) throw new UnauthorizedError(message, code);
    // 5xx sem corpo da API = o proxy não alcançou o servidor (fora do ar).
    if (detail === null && GATEWAY_STATUSES.has(response.status)) {
      throw new ServiceUnavailableError();
    }
    throw new ApiError(message, code, response.status);
  }
  return response;
}

/** Leituras iguais ainda em andamento: duas partes da tela dividem a mesma resposta. */
const reading = new Map<string, Promise<unknown>>();

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  // Só a leitura simples (sem corpo, sinal ou header próprio) pode ser dividida.
  if (init !== undefined) {
    if ((init.method ?? "GET").toUpperCase() === "GET") return read<T>(path, init);
    // Depois de uma gravação ninguém pega carona numa leitura de antes dela.
    reading.clear();
    try {
      return await read<T>(path, init);
    } finally {
      reading.clear();
    }
  }
  const key = `${getActivePortfolio() ?? ""} ${path}`;
  const running = reading.get(key);
  if (running) return running as Promise<T>;
  const started = read<T>(path).finally(() => {
    if (reading.get(key) === started) reading.delete(key);
  });
  reading.set(key, started);
  return started;
}

async function read<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await send(path, init);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function postJson<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
  });
}

type ApiDetail = { detail: string | null; code: string | null };

async function apiDetail(response: Response): Promise<ApiDetail> {
  try {
    const data = (await response.json()) as { detail?: unknown; code?: unknown };
    const code = typeof data.code === "string" ? data.code : null;
    if (typeof data.detail === "string") return { detail: data.detail, code };
    // Validação do formato (lista do FastAPI, em inglês): mensagem única em português.
    if (Array.isArray(data.detail))
      return {
        detail: "Algum campo veio fora do formato aceito. Confira e tente de novo.",
        code,
      };
    return { detail: null, code };
  } catch {
    return { detail: null, code: null }; // resposta sem JSON (ex.: proxy sem a API no ar)
  }
}

/** true se a API respondeu ao /health (usado para reconectar sozinho). */
export async function checkHealth(): Promise<boolean> {
  try {
    const response = await fetch("/api/health", { cache: "no-store" });
    return response.ok;
  } catch {
    return false;
  }
}

export type ExportedFile = { blob: Blob; fileName: string };

const FALLBACK_EXPORT_NAME = "carteira-export.json";

/** Nome sugerido pelo `Content-Disposition`, aceitando só caracteres seguros. */
export function attachmentName(response: Response): string {
  const header = response.headers.get("content-disposition") ?? "";
  const match = /filename="([\w.-]+)"/.exec(header);
  return match?.[1] ?? FALLBACK_EXPORT_NAME;
}
export type LegalSource = { citation: string; url: string };

export function jsonRequest<T>(path: string, method: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method,
    body: body === undefined ? undefined : JSON.stringify(body),
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
  });
}

export const id = encodeURIComponent;
