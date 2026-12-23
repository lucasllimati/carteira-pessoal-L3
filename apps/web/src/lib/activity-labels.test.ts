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

  it("nas chaves de acesso, tira a frase que o rótulo já diz e deixa o nome do aparelho", () => {
    expect(activityDetail("Passkey cadastrada: Celular", "passkey.added")).toBe("Celular");
    expect(activityDetail("Passkey renomeada: Notebook", "passkey.renamed")).toBe("Notebook");
    expect(activityDetail("Passkey removida: Celular", "passkey.removed")).toBe("Celular");
    expect(activityDetail("Passkey recusada: Celular", "passkey.refused")).toBe("Celular");
    expect(activityDetail("Entrada com a passkey Celular", "passkey.login")).toBe("Celular");
    expect(
      activityDetail("Contador da passkey não subiu (possível cópia): Celular", "passkey.cloned"),
    ).toBe("Celular");
    // Texto que não segue o padrão fica como veio; fora de passkey.* nada muda.
    expect(activityDetail("outro texto", "passkey.added")).toBe("outro texto");
    expect(activityDetail("Passkey cadastrada: X", "event.updated")).toBe("Passkey cadastrada: X");
  });

  it("mantém o resto como veio e aceita detalhe vazio", () => {
    expect(activityDetail("1 sessão encerrada")).toBe("1 sessão encerrada");
    expect(activityDetail(null)).toBeNull();
    expect(activityDetail("")).toBeNull();
  });
});
