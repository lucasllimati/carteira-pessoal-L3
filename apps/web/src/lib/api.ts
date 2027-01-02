/**
 * Cliente da API: a porta de entrada das telas (`import * as api from "@/lib/api"`).
 * Cada área tem o seu arquivo em `api/`; daqui sai tudo junto, menos o que é interno do cliente.
 *
 * Cliente da API. Tudo passa por `/api/*`, que o Next repassa para a API
 * (`next.config.ts`), então o cookie de sessão é do mesmo site e HttpOnly.
 * Valores monetários chegam como string decimal e só viram número na exibição.
 */
export type { AssetGroup, CodePart } from "./income-groups";
export {
  ApiError,
  UnauthorizedError,
  ServiceUnavailableError,
  checkHealth,
  type ExportedFile,
} from "./api/client";
export * from "./api/account";
export * from "./api/admin";
export * from "./api/analysis";
export * from "./api/assets";
export * from "./api/dollar";
export * from "./api/bank";
export * from "./api/budget";
export * from "./api/debts";
export * from "./api/family";
export * from "./api/finance";
export * from "./api/holdings";
export * from "./api/imports";
export * from "./api/income";
export * from "./api/payables";
export * from "./api/planning";
export * from "./api/portfolio";
export * from "./api/prices";
export * from "./api/technicals";
export * from "./api/treasury";
export * from "./api/funding";
export * from "./api/links";
export * from "./api/notices";
export * from "./api/review";
export * from "./api/tax";
export * from "./api/trades";
