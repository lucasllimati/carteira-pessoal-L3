/** Administração (ADR 0033). */
import { postJson, request } from "./client";

// --- Administração (ADR 0033): só contas marcadas no servidor; as outras recebem 404. ---

/** `code` do 403 quando a tela venceu: pede a senha e o código de novo. */
export const ADMIN_LOCKED_CODE = "admin_locked";

export type AdminAccess = { unlocked_until: string | null };
export type AdminPerson = {
  id: string;
  email: string;
  created_at: string;
  admin: boolean;
  two_factor: boolean;
  passkeys: number;
  devices: { device: string | null; last_seen_at: string }[];
};
export type AdminInvite = {
  code: string;
  created_at: string;
  expires_at: string;
  used_at: string | null;
};
export type AdminHealth = {
  version: string;
  database_current: boolean;
  encryption_ready: boolean;
  invite_only: boolean;
  two_factor_required: boolean;
  backup_configured: boolean;
  backup_encrypted: boolean;
  backup_copy_configured: boolean;
  last_backup_at: string | null;
};
export type AdminAuditEvent = { email: string; action: string; created_at: string };

export const adminAccess = () => request<AdminAccess>("/admin/access");
export const adminUnlock = (password: string, code: string) =>
  postJson<AdminAccess>("/admin/unlock", { password, code });
export const adminLock = () => request<void>("/admin/lock", { method: "POST" });
export const adminPeople = () => request<AdminPerson[]>("/admin/people");
export const adminInvites = () => request<AdminInvite[]>("/admin/invites");
export const adminHealth = () => request<AdminHealth>("/admin/health");
export const adminAudit = () => request<AdminAuditEvent[]>("/admin/audit");
export const adminResetLink = (personId: string) =>
  request<{ token: string }>(`/admin/people/${personId}/reset-link`, { method: "POST" });
export const adminDisableTwoFactor = (personId: string) =>
  request<void>(`/admin/people/${personId}/disable-2fa`, { method: "POST" });
export const adminEndSessions = (personId: string) =>
  request<{ ended: number }>(`/admin/people/${personId}/end-sessions`, { method: "POST" });
export const adminCreateInvite = () =>
  request<{ token: string }>("/admin/invites", { method: "POST" });
export const adminRevokeInvite = (code: string) =>
  request<void>(`/admin/invites/${encodeURIComponent(code)}`, { method: "DELETE" });
export const adminBackup = () =>
  request<{ last_backup_at: string | null; copied: boolean | null }>("/admin/backup", {
    method: "POST",
  });
