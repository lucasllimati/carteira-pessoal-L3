/** Conta, acesso, aparelhos, avisos, exportação e lixeira. */
import type { CurrencyCode } from "../format";
import { attachmentName, type ExportedFile, jsonRequest, postJson, request, send } from "./client";

/**
 * `two_factor` e `two_factor_setup_required` só vêm de `/auth/me`. O segundo diz que este
 * servidor só abre os dados com a verificação em duas etapas, e a pessoa ainda não a ligou.
 */
export type Account = {
  email: string;
  two_factor?: boolean;
  two_factor_setup_required?: boolean;
  /** Abre a tela Administração (ADR 0033); a API confere de novo em todo pedido. */
  admin?: boolean;
};

/** `code` do 403 de quem ainda não ligou a verificação em duas etapas obrigatória. */
export const TWO_FACTOR_SETUP_CODE = "two_factor_setup_required";

export const me = () => request<Account>("/auth/me");
/** Com a verificação em duas etapas ligada, a senha certa pede o código (`two_factor_required`). */
export type LoginResult = { email: string | null; two_factor_required: boolean };

export const login = (email: string, password: string) =>
  postJson<LoginResult>("/auth/login", { email, password });
/** Segunda etapa: código do aplicativo autenticador ou um código de recuperação. */
/** O que entrar devolve; o resto da conta vem do `me`. */
export type SignedIn = Pick<Account, "email">;
export const loginSecondStep = (code: string) => postJson<SignedIn>("/auth/login/2fa", { code });
export const register = (email: string, password: string, invite?: string) =>
  postJson<SignedIn>("/auth/register", invite ? { email, password, invite } : { email, password });
export const logout = () => request<void>("/auth/logout", { method: "POST" });

/**
 * LGPD: todos os dados da conta em JSON, como arquivo para baixar. Pede a senha (e o código,
 * com o 2FA ligado): o cookie sozinho, se roubado, não leva os dados.
 */
export async function exportData(password: string, code?: string): Promise<ExportedFile> {
  const response = await send("/account/export", {
    method: "POST",
    body: JSON.stringify({ password, code: code || undefined }),
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
  });
  return { blob: await response.blob(), fileName: attachmentName(response) };
}

/**
 * Encerra as sessões dos outros aparelhos (pede a senha e, com o 2FA ligado, um código);
 * devolve quantas caíram.
 */
export async function revokeOtherSessions(password: string, code?: string): Promise<number> {
  const result = await postJson<{ revoked: number }>("/account/sessions/revoke-others", {
    password,
    code: code || undefined,
  });
  return result.revoked;
}

/**
 * Troca a senha (pede a atual e, com o 2FA ligado, um código). Os outros aparelhos saem;
 * este recebe um cookie de sessão novo.
 */
export const changePassword = (currentPassword: string, newPassword: string, code?: string) =>
  postJson<void>("/account/password", {
    current_password: currentPassword,
    new_password: newPassword,
    code: code || undefined,
  });

/** Senha nova com o link de uso único gerado por quem administra o app (sem login). */
export const resetPassword = (token: string, newPassword: string) =>
  postJson<void>("/auth/password/reset", { token, new_password: newPassword });

/** Apaga a conta: senha, a palavra de confirmação e, com o 2FA ligado, um código. */
export const deleteAccount = (password: string, confirmation: string, code?: string) =>
  postJson<void>("/account/delete", { password, confirmation, code: code || undefined });

export type BackupStatus = { configured: boolean; last_at: string | null };
export const getBackupStatus = () => request<BackupStatus>("/account/backup-status");

// --- Verificação em duas etapas -------------------------------------------------

export type TwoFactorStatus = { enabled: boolean; recovery_codes_left: number };
export type TwoFactorSetup = { secret: string; qr_data_uri: string };

export const getTwoFactor = () => request<TwoFactorStatus>("/account/2fa");
export const setupTwoFactor = (password: string) =>
  postJson<TwoFactorSetup>("/account/2fa/setup", { password });
export const enableTwoFactor = (code: string) =>
  postJson<{ recovery_codes: string[] }>("/account/2fa/enable", { code });
export const disableTwoFactor = (password: string, code: string) =>
  postJson<void>("/account/2fa/disable", { password, code });
export const newRecoveryCodes = (password: string, code: string) =>
  postJson<{ recovery_codes: string[] }>("/account/2fa/recovery-codes", { password, code });

// --- Passkeys (ADR 0022) ---------------------------------------------------------

export type Passkey = {
  id: string;
  name: string;
  created_at: string;
  last_used_at: string | null;
  backed_up: boolean;
};
/** `publicKey` em JSON (base64url); `lib/passkeys.ts` converte para o navegador. */
export type PasskeyOptions = { publicKey: Record<string, unknown> };

export const listPasskeys = () => request<Passkey[]>("/account/passkeys");
/** Reautenticação (senha e, com o 2FA, o código) e o desafio do cadastro. */
export const passkeyRegistrationOptions = (password: string, code?: string) =>
  postJson<PasskeyOptions>("/account/passkeys/options", code ? { password, code } : { password });
export const addPasskey = (name: string, credential: Record<string, unknown>) =>
  postJson<Passkey>("/account/passkeys", { name, credential });
export const renamePasskey = (id: string, name: string) =>
  request<Passkey>(`/account/passkeys/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify({ name }),
    headers: { "Content-Type": "application/json" },
  });
export const removePasskey = (id: string, password: string, code?: string) =>
  postJson<void>(
    `/account/passkeys/${encodeURIComponent(id)}/remove`,
    code ? { password, code } : { password },
  );
export const passkeyLoginOptions = () => postJson<PasskeyOptions>("/auth/passkey/options", {});
export const loginWithPasskey = (credential: Record<string, unknown>) =>
  postJson<SignedIn>("/auth/passkey", { credential });

// --- Avisos no celular (ADR 0038) ---------------------------------------------------

export type PhoneDevice = {
  id: string;
  label: string | null;
  /** Avisa também preço teto e P/VP (os códigos vão ao provedor de cotações). */
  prices: boolean;
  created_at: string;
  /** SHA-256 do endereço, para reconhecer este aparelho. */
  fingerprint: string;
};
export type PhoneNotices = {
  public_key: string;
  /** O aviso pode dizer quem deve e quanto, em todos os aparelhos da pessoa. */
  details: boolean;
  dollar_below: string | null;
  devices: PhoneDevice[];
};

export const getPhoneNotices = () => request<PhoneNotices>("/phone-notices");
export const savePhoneDevice = (endpoint: string, prices: boolean) =>
  request<{ delivered: boolean }>("/phone-notices/device", {
    method: "PUT",
    body: JSON.stringify({ endpoint, prices }),
    headers: { "Content-Type": "application/json" },
  });
export const setNoticeDetails = (details: boolean) =>
  request<void>("/phone-notices/details", {
    method: "PUT",
    body: JSON.stringify({ details }),
    headers: { "Content-Type": "application/json" },
  });
export const removePhoneDevice = (id: string) =>
  request<void>(`/phone-notices/device/${encodeURIComponent(id)}`, { method: "DELETE" });

// --- Aparelhos conectados ---------------------------------------------------------

export type DeviceSession = {
  id: string;
  /** Rótulo de lista fixa ("Chrome no Windows"); nulo quando não deu para saber. */
  device: string | null;
  created_at: string;
  /** Com até uma hora de atraso. */
  last_seen_at: string;
  expires_at: string;
  current: boolean;
};

export const getSessions = () => request<DeviceSession[]>("/account/sessions");

/** Desconecta um aparelho da lista; pede a senha e, com o 2FA ligado, um código. */
export const revokeSession = (id: string, password: string, code?: string) =>
  postJson<void>(`/account/sessions/${encodeURIComponent(id)}/revoke`, {
    password,
    code: code || undefined,
  });

// --- Atividade da conta ----------------------------------------------------------

export type ActivityItem = { id: string; action: string; detail: string; created_at: string };

export const getActivity = () => request<ActivityItem[]>("/account/activity");

// --- Lixeira (30 dias) ---------------------------------------------------------------

export type TrashItem = {
  id: string;
  kind: "trade" | "income" | "holding" | "transaction";
  /** Código do ativo, nome do investimento ou descrição do lançamento. */
  name: string;
  /** Compra ou venda; nos proventos, o tipo. */
  side: string | null;
  on_date: string | null;
  amount: string | null;
  currency: CurrencyCode | null;
  /** Quantos foram apagados de uma vez. */
  count: number;
  deleted_at: string;
  until: string;
};
export const listTrash = () => request<TrashItem[]>("/trash");
export const restoreTrash = (itemId: string) =>
  jsonRequest<void>(`/trash/${encodeURIComponent(itemId)}/restore`, "POST");
export const forgetTrash = (itemId: string) =>
  jsonRequest<void>(`/trash/${encodeURIComponent(itemId)}`, "DELETE");
export const emptyTrash = () => jsonRequest<void>("/trash", "DELETE");

/** Avisar no celular quando o dólar (PTAX) chegar a este valor ou menos; nulo desliga. */
export const setDollarNotice = (dollar_below: string | null) =>
  jsonRequest<void>("/phone-notices/dollar", "PUT", { dollar_below });
