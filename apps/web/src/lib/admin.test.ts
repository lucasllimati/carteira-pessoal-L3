import { describe, expect, it } from "vitest";

import { entersWith, healthChecks, inviteState, inviteUrl, resetUrl } from "./admin";
import { activityLabel } from "./activity-labels";
import type { AdminHealth } from "./api";

const NOW = new Date("2026-12-25T12:00:00Z");
const HEALTH: AdminHealth = {
  version: "1.0.0",
  database_current: true,
  encryption_ready: true,
  invite_only: true,
  two_factor_required: true,
  backup_configured: true,
  backup_encrypted: true,
  backup_copy_configured: true,
  last_backup_at: "2026-12-24T12:00:00Z",
};
const wrong = (change: Partial<AdminHealth>) =>
  healthChecks({ ...HEALTH, ...change }, NOW)
    .filter((check) => !check.ok)
    .map((check) => check.label);

describe("administração", () => {
  it("o segredo dos links vai depois do #", () => {
    expect(resetUrl("https://a.example", "tok")).toBe("https://a.example/redefinir-senha#tok");
    expect(inviteUrl("https://a.example", "tok")).toBe("https://a.example/#convite=tok");
  });

  it("diz a situação do convite; só o pendente pode ser cancelado", () => {
    const invite = {
      code: "abc",
      created_at: "2026-12-20T12:00:00Z",
      expires_at: "2026-12-27T12:00:00Z",
      used_at: null,
    };
    expect(inviteState(invite, NOW).pending).toBe(true);
    expect(inviteState({ ...invite, expires_at: "2026-12-25T12:00:00Z" }, NOW)).toEqual({
      label: "Venceu sem uso",
      pending: false,
    });
    expect(inviteState({ ...invite, used_at: "2026-12-21T12:00:00Z" }, NOW).pending).toBe(false);
  });

  it("diz como a pessoa entra", () => {
    expect(entersWith({ two_factor: false, passkeys: 0 })).toBe("Só senha");
    expect(entersWith({ two_factor: true, passkeys: 1 })).toBe("Senha e código, 1 chave de acesso");
  });

  it("a saúde só reclama do que falta", () => {
    expect(wrong({})).toEqual([]);
    expect(wrong({ last_backup_at: null })).toEqual(["Backup"]);
    expect(wrong({ last_backup_at: "2026-12-10T12:00:00Z" })).toEqual(["Backup"]);
    expect(wrong({ backup_encrypted: false })).toEqual(["Backup"]);
    expect(wrong({ invite_only: false, database_current: false })).toEqual([
      "Banco de dados",
      "Contas novas",
    ]);
  });

  it("as ações novas têm nome em português", () => {
    for (const action of ["admin.unlocked", "admin.reset_link", "sessions.ended_by_admin"])
      expect(activityLabel(action)).not.toBe("Alteração na conta");
  });
});
