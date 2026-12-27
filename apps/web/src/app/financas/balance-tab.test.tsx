import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { AccountClosing, BalanceCause, Closing, FinanceTransaction } from "@/lib/api";

import { BalanceChart } from "./balance-chart";
import { BalanceCheckCard } from "./balance-check-card";
import { CloseMonthCard } from "./balance-tab";
import { CashAhead } from "./cash-ahead-card";

vi.mock("@/components/confirm-dialog", () => ({ useConfirm: () => async () => true }));

const run = vi.fn();
const text = (node: React.ReactElement) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");
const account = (over: Partial<AccountClosing> = {}): AccountClosing => ({
  account_id: "a",
  name: "Conta",
  currency: "BRL",
  opening_balance: "10.00",
  opening_date: "2026-03-01",
  starting: "10.00",
  balance: "350.00",
  days: [
    { day: "2026-11-01", came_in: "400.00", went_out: "0.00", balance: "410.00" },
    { day: "2026-11-02", came_in: "0.00", went_out: "60.00", balance: "350.00" },
  ],
  checked_on: null,
  bank_balance: null,
  difference: null,
  statement_balance: null,
  causes: [],
  ...over,
});
const differs = (causes: BalanceCause[]) =>
  account({ checked_on: "2026-11-30", bank_balance: "0.00", difference: "350.00", causes });
const check = (item: AccountClosing, { closed = false, hidden = false } = {}) =>
  text(
    <BalanceCheckCard
      account={item}
      month="2026-11"
      asOf="2026-11-30"
      closed={closed}
      hidden={hidden}
      busy={false}
      run={run}
      onOpen={run}
    />,
  );
const month = (over: Partial<Closing> = {}): Closing => ({
  month: "2026-11",
  as_of: "2026-11-30",
  over: true,
  closed: false,
  ready: false,
  pending: 0,
  accounts: [account()],
  last_closed: null,
  ...over,
});
const close = (data: Closing) =>
  renderToStaticMarkup(
    <CloseMonthCard
      data={data}
      hidden={false}
      busy={false}
      run={run}
      onAccount={run}
      onOpen={run}
    />,
  );

describe("Saldo da conta", () => {
  it("mostra o que entrou, saiu e o menor saldo, e esconde os valores", () => {
    const shown = text(<BalanceChart account={account()} hidden={false} />);
    expect(shown).toMatch(/Entrou R\$\s400,00/);
    expect(shown).toMatch(/Saiu R\$\s60,00/);
    expect(shown).toMatch(/Menor saldo R\$\s350,00 em 02\/11\/2026/);
    expect(text(<BalanceChart account={account()} hidden />)).not.toMatch(/400,00|60,00|350,00/);
  });
});

describe("Bate com o banco?", () => {
  it("pede o saldo do dia e oferece o do extrato", () => {
    expect(check(account())).toContain("Saldo no banco em 30/11/2026");
    expect(check(account({ statement_balance: "0.00" }))).toContain("Usar este saldo");
  });

  it("diz para que lado está a diferença e o que fazer com cada causa", () => {
    const entry = (id: string, origin: string) =>
      ({
        id,
        origin,
        description: "Pix Ana",
        amount: "350.00",
        posted_on: "2026-11-10",
      }) as FinanceTransaction;
    const found = check(
      differs([
        {
          kind: "duplicate",
          explains: true,
          entries: [entry("1", "manual"), entry("2", "ofx")],
          start: null,
          end: null,
        },
        { kind: "gap", explains: false, entries: [], start: "2026-11-12", end: "2026-11-28" },
        { kind: "opening", explains: false, entries: [], start: null, end: null },
      ]),
    );
    expect(found).toMatch(/R\$\s350,00 a mais/);
    expect(found).toContain("explica a diferença toda");
    for (const action of ["Excluir o lançado à mão", "Importar extrato", "Ver a conta"])
      expect(found).toContain(action);
    expect(found).toContain("Criar ajuste");
    expect(check(differs([]), { hidden: true })).not.toContain("350,00");
  });

  it("no mês fechado, não oferece mudar nada", () => {
    const found = check(differs([]), { closed: true });
    expect(found).not.toMatch(/Criar ajuste|Mudar o saldo/);
  });
});

describe("Próximos dias", () => {
  const day = (day: string, balance: string, items: { name: string; amount: string }[] = []) => ({
    day,
    balance,
    items: items.map((item) => ({ ...item, kind: "recurring" as const })),
  });
  const ahead = (short_on: string | null, hidden = false) =>
    text(
      <CashAhead
        data={{
          start: "100.00",
          days: [
            day("2026-12-26", "100.00"),
            day("2026-12-27", "-50.00", [{ name: "Aluguel", amount: "-150.00" }]),
          ],
          short_on,
          missing: "50.00",
          saved: "0.00",
          owed: "80.00",
        }}
        hidden={hidden}
        onOpen={run}
      />,
    );

  it("avisa o dia, quanto falta e o que resolveria", () => {
    const shown = ahead("2026-12-27");
    expect(shown).toMatch(/Pode faltar dinheiro em .*27/);
    expect(shown).toMatch(/Faltam R\$\s50,00/);
    expect(shown).toContain("Ver quem deve");
    expect(shown).toContain("Aluguel");
    expect(ahead("2026-12-27", true)).not.toMatch(/50,00|80,00/);
    expect(ahead(null)).toContain("dá para as contas marcadas");
  });
});

describe("Fechar o mês", () => {
  const ok = account({ checked_on: "2026-11-30", bank_balance: "350.00", difference: "0.00" });

  it("só libera com tudo conferido; pendência não impede", () => {
    expect(close(month())).toMatch(/disabled=""[^>]*>Fechar/);
    const ready = close(month({ accounts: [ok], ready: true, pending: 4 }));
    expect(ready).not.toContain('disabled=""');
    expect(ready).toContain("4 lançamentos");
  });

  it("fechado, avisa se o saldo mudou depois", () => {
    expect(close(month({ closed: true, ready: true, accounts: [ok] }))).not.toContain("mudou");
    expect(close(month({ closed: true }))).toContain("mudou depois de fechado");
  });
});
