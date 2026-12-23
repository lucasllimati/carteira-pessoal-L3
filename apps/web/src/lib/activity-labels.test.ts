import { describe, expect, it } from "vitest";

import { ACTION_LABEL, activityDetail, activityLabel } from "./activity-labels";

describe("activityLabel", () => {
  it("traduz o código de auditoria", () => {
    expect(activityLabel("password.changed")).toBe("Senha alterada");
    expect(activityLabel("finance.transaction_created")).toBe("Transação criada");
    expect(activityLabel("sessions.revoked")).toBe("Outros dispositivos desconectados");
  });

  it("código sem rótulo vira frase genérica, nunca o código cru", () => {
    expect(activityLabel("coisa.nova_da_api")).toBe("Alteração na conta");
  });

  it("nenhum rótulo é um código cru nem usa o plural entre parênteses", () => {
    for (const [code, label] of Object.entries(ACTION_LABEL)) {
      expect(label, code).not.toMatch(/^[a-z0-9_]+\.[a-z0-9_.]+$/);
      expect(label, code).not.toMatch(/\(s\)|\(ões\)/);
      expect(label.length, code).toBeGreaterThan(3);
    }
  });
});

describe("activityDetail", () => {
  it("escreve o tipo da categoria em português", () => {
    expect(activityDetail("expense")).toBe("de despesa");
    expect(activityDetail("income")).toBe("de receita");
  });

  it("mantém o resto como veio e aceita detalhe vazio", () => {
    expect(activityDetail("1 sessão encerrada")).toBe("1 sessão encerrada");
    expect(activityDetail(null)).toBeNull();
    expect(activityDetail("")).toBeNull();
  });
});
