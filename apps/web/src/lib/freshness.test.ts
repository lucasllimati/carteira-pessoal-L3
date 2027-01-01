import { describe, expect, it } from "vitest";

import type { BankLink, FinanceAccount, FinanceImport, Holding, Position } from "./api";
import {
  backupCheck,
  banksCheck,
  holdingsCheck,
  investmentsCheck,
  ordered,
  quotesCheck,
  statementCheck,
} from "./freshness";

const NOW = new Date("2026-12-27T12:00:00Z");
const link = (more: Partial<BankLink> = {}): BankLink => ({
  id: "1",
  account_id: "a",
  bank: "Nubank",
  since: "2026-12-01",
  status: "ok",
  synced_at: "2026-12-27T08:00:00Z",
  due: false,
  ...more,
});
const account = (id: string, name: string) => ({ id, name, archived: false }) as FinanceAccount;
const file = (account_id: string, created_at: string) =>
  ({ account_id, created_at }) as FinanceImport;

describe("Tudo em dia?", () => {
  it("bancos: certo, autorização vencida e leitura parada", () => {
    expect(banksCheck([], NOW).ok).toBeNull();
    expect(banksCheck([link()], NOW)).toMatchObject({ ok: true, action: null });
    expect(banksCheck([link({ status: "renew" })], NOW).detail).toContain("Renove na Pluggy");
    const old = banksCheck([link({ synced_at: "2026-12-10T08:00:00Z" })], NOW);
    expect(old).toMatchObject({ ok: false, detail: "Nubank: sem leitura desde 10/12/2026." });
  });

  it("extratos: só cobra a conta que usa arquivo e não está ligada ao banco", () => {
    const accounts = [account("a", "Nubank"), account("b", "Inter"), account("c", "Dinheiro")];
    const imports = [file("a", "2026-09-01T08:00:00Z"), file("b", "2026-10-01T08:00:00Z")];
    const found = statementCheck(accounts, [link()], imports, NOW);
    expect(found.ok).toBe(false);
    expect(found.detail).toBe("Sem extrato há mais de um mês: Inter.");
    expect(statementCheck(accounts, [], [], NOW).ok).toBeNull();
  });

  it("cotações: desligadas não são erro; ativo sem cotação recente é", () => {
    const fresh = { ticker: "ITSA4", quote_as_of: "2026-12-26T20:00:00Z" } as Position;
    const none = { ticker: "XPTO3", quote_as_of: null } as Position;
    expect(quotesCheck([fresh], false, NOW).ok).toBeNull();
    expect(quotesCheck([fresh], true, NOW).ok).toBe(true);
    expect(quotesCheck([fresh, none], true, NOW).detail).toBe(
      "1 ativo sem cotação recente: XPTO3.",
    );
  });

  it("saldos: com indexador, não ter saldo informado não é atraso", () => {
    const base = { closed: false, as_of: null, indexer: null } as Holding;
    expect(holdingsCheck([base], NOW).ok).toBe(false);
    expect(holdingsCheck([{ ...base, indexer: "cdi" } as unknown as Holding], NOW).ok).toBe(true);
    expect(holdingsCheck([{ ...base, as_of: "2026-10-01" }], NOW).ok).toBe(false);
    // O mesmo prazo do aviso da Renda fixa: 35 dias.
    expect(holdingsCheck([{ ...base, as_of: "2026-11-20" }], NOW).ok).toBe(false);
  });

  it("o que resolver vem primeiro, e o que não é usado por último", () => {
    const items = [
      investmentsCheck([], NOW),
      backupCheck({ configured: true, last_at: "2026-12-26T08:00:00Z" }, NOW),
      backupCheck({ configured: true, last_at: null }, NOW),
    ];
    expect(ordered(items).map((item) => item.ok)).toEqual([false, true, null]);
  });
});
