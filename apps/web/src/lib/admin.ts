/** Textos e contas da tela Administração (ADR 0033). Sem chamada à API: testável. */
import type { AdminHealth, AdminInvite, AdminPerson } from "./api";
import { count } from "./plural";

const moment = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });
const DAY = 24 * 60 * 60 * 1000;
/** Depois disso o cartão pede um backup novo (a mesma régua do aviso da visão geral). */
const STALE_BACKUP_DAYS = 7;

export const when = (iso: string): string => moment.format(new Date(iso));

/** Os endereços com o segredo depois do `#`, que o navegador não envia ao servidor. */
export const resetUrl = (origin: string, token: string) => `${origin}/redefinir-senha#${token}`;
export const inviteUrl = (origin: string, token: string) => `${origin}/#convite=${token}`;

export type InviteState = { label: string; pending: boolean };

export function inviteState(invite: AdminInvite, now: Date): InviteState {
  if (invite.used_at) return { label: `Usado em ${when(invite.used_at)}`, pending: false };
  if (new Date(invite.expires_at) <= now) return { label: "Venceu sem uso", pending: false };
  return { label: `Vale até ${when(invite.expires_at)}`, pending: true };
}

/** Como a pessoa entra, numa linha: "Só senha", "Senha e código", com as chaves de acesso. */
export function entersWith(person: Pick<AdminPerson, "two_factor" | "passkeys">): string {
  const base = person.two_factor ? "Senha e código" : "Só senha";
  if (person.passkeys === 0) return base;
  return `${base}, ${count(person.passkeys, "chave de acesso", "chaves de acesso")}`;
}

export type Check = { label: string; ok: boolean; detail: string };

/** A saúde do servidor como lista de itens certos ou a resolver, com o que fazer. */
export function healthChecks(health: AdminHealth, now: Date): Check[] {
  const age = health.last_backup_at
    ? Math.floor((now.getTime() - new Date(health.last_backup_at).getTime()) / DAY)
    : null;
  const recent = age !== null && age <= STALE_BACKUP_DAYS;
  return [
    {
      label: "Backup",
      ok: health.backup_configured && health.backup_encrypted && recent,
      detail: !health.backup_configured
        ? "Falta escolher a pasta (BACKUP_DIR no .env)."
        : !health.backup_encrypted
          ? "Falta a chave que cifra o arquivo (BACKUP_AGE_RECIPIENT no .env)."
          : health.last_backup_at === null
            ? "Nenhum backup ainda. Faça o primeiro agora."
            : recent
              ? `Último em ${when(health.last_backup_at)}.`
              : `O último foi em ${when(health.last_backup_at)}. Faça um novo.`,
    },
    {
      label: "Cópia em outro disco",
      ok: health.backup_copy_configured,
      detail: health.backup_copy_configured
        ? "Cada backup vai também para a segunda pasta."
        : "Sem ela, perder o computador é perder os backups (BACKUP_COPY_DIR no .env).",
    },
    {
      label: "Banco de dados",
      ok: health.database_current,
      detail: health.database_current
        ? "Na versão certa para este app."
        : "Falta rodar as migrações: feche o app e abra com pnpm start:all.",
    },
    {
      label: "Chave que cifra os dados",
      ok: health.encryption_ready,
      detail: health.encryption_ready
        ? "Configurada."
        : "Falta a APP_MASTER_KEY no .env: Finanças e a verificação em duas etapas não abrem.",
    },
    {
      label: "Contas novas",
      ok: health.invite_only,
      detail: health.invite_only
        ? "Só com convite."
        : "Qualquer pessoa que abrir o endereço cria uma conta. Feche antes de publicar.",
    },
    {
      label: "Verificação em duas etapas",
      ok: health.two_factor_required,
      detail: health.two_factor_required
        ? "Obrigatória para todos."
        : "Cada pessoa escolhe. Exija de todos antes de publicar.",
    },
  ];
}
