import { describe, expect, it } from "vitest";

import {
  addDays,
  buildAgenda,
  groupAgenda,
  isIncoming,
  nextDays,
  toIcs,
  type AgendaItem,
  type AgendaSources,
  settlesEarlier,
} from "./agenda";

const TODAY = "2026-12-05";

function sources(extra: Partial<AgendaSources> = {}): AgendaSources {
  return { darfs: [], invoices: [], events: [], announced: [], ...extra };
}

const darf = (month: string, due: string, value = "150.00") => ({
  month,
  due_date: due,
  darf: value,
});

const invoice = (due: string, total: string, paid = "0.00") => ({
  card_id: "c1",
  card_name: "Cartão azul",
  month: due.slice(0, 7),
  due,
  total,
  paid,
  status: "closed" as const,
  currency: "BRL" as const,
});

const event = (id: string, pay_date: string, ticker = "MXRF11") => ({
  id,
  ticker,
  kind: "rendimento" as const,
  pay_date,
  amount: "40.00",
  currency: "BRL" as const,
  source: "manual" as const,
});

const announced = (pay_date: string, amount: string | null, ticker = "ITSA4") => ({
  ticker,
  kind: "jcp" as const,
  com_date: "2026-12-01",
  pay_date,
  amount,
});

describe("DARF com o custo de uma venda faltando", () => {
  it("o valor vem marcado para conferir", () => {
    const due = darf("2026-11", "2026-12-31");
    const [sure] = buildAgenda(sources({ darfs: [due] }), TODAY, 60).upcoming;
    const [doubtful] = buildAgenda(
      sources({ darfs: [{ ...due, uncertain: true }] }),
      TODAY,
      60,
    ).upcoming;

    expect([sure.estimated, sure.note]).toEqual([false, undefined]);
    expect([doubtful.estimated, doubtful.note]).toEqual([true, "a conferir"]);
  });
});

describe("addDays", () => {
  it("vira o mês e o ano", () => {
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2026-02-28", 1)).toBe("2026-03-01");
  });
});

describe("buildAgenda", () => {
  it("junta as fontes em ordem de data, só dentro da janela", () => {
    const agenda = buildAgenda(
      sources({
        darfs: [darf("2026-11", "2026-12-31")],
        invoices: [invoice("2026-12-10", "900.00")],
        events: [event("e1", "2026-12-15"), event("e2", "2027-06-15"), event("e3", "2026-11-15")],
      }),
      TODAY,
      60,
    );

    expect(agenda.upcoming.map((i) => [i.kind, i.date])).toEqual([
      ["invoice", "2026-12-10"],
      ["income", "2026-12-15"],
      ["darf", "2026-12-31"],
    ]);
    expect(agenda.overdue).toEqual([]);
  });

  it("separa o que venceu sem pagamento e mostra só o que falta da fatura", () => {
    const agenda = buildAgenda(
      sources({
        darfs: [darf("2026-10", "2026-11-30")],
        invoices: [
          invoice("2026-11-10", "900.00", "300.00"),
          invoice("2026-12-04", "50.00", "50.00"),
        ],
      }),
      TODAY,
      60,
    );

    expect(agenda.overdue.map((i) => [i.kind, i.amount])).toEqual([
      ["invoice", "600.00"],
      ["darf", "150.00"],
    ]);
    expect(agenda.upcoming).toEqual([]);
  });

  it("não repete o anunciado que já virou provento e ignora o sem valor", () => {
    const agenda = buildAgenda(
      sources({
        events: [{ ...event("e1", "2026-12-20", "ITSA4"), kind: "jcp", source: "auto" }],
        announced: [
          announced("2026-12-20", "10.00"),
          announced("2026-12-22", null),
          announced("2026-12-23", "12.00"),
        ],
      }),
      TODAY,
      60,
    );

    expect(agenda.upcoming.map((i) => [i.date, i.estimated])).toEqual([
      ["2026-12-20", true],
      ["2026-12-23", true],
    ]);
  });

  it("o que vence hoje ainda não está atrasado", () => {
    const agenda = buildAgenda(sources({ invoices: [invoice(TODAY, "10.00")] }), TODAY, 60);

    expect([agenda.upcoming.length, agenda.overdue.length]).toEqual([1, 0]);
  });
});

describe("toIcs", () => {
  const items = buildAgenda(
    sources({
      invoices: [{ ...invoice("2026-12-31", "900.00"), card_name: "Casa; carro, viagem" }],
      events: [event("e1", "2026-12-15")],
    }),
    TODAY,
    60,
  ).upcoming;
  const options = { stamp: "2026-12-05T12:00:00.000Z", format: (a: string) => `R$ ${a}` };

  it("gera um evento de dia inteiro por item, com identificador estável", () => {
    const text = toIcs(items, { ...options, withValues: false });

    expect(text.startsWith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n")).toBe(true);
    expect(text.endsWith("END:VCALENDAR\r\n")).toBe(true);
    expect(text.match(/BEGIN:VEVENT/g)).toHaveLength(2);
    expect(text).toContain("UID:invoice-c1-2026-12@carteira\r\n");
    expect(text).toContain("DTSTART;VALUE=DATE:20261231\r\nDTEND;VALUE=DATE:20270101\r\n");
    expect(text).toContain("DTSTAMP:20261205T120000Z\r\n");
  });

  it("sem pedir, nenhum valor sai no arquivo", () => {
    expect(toIcs(items, { ...options, withValues: false })).not.toContain("R$");
    expect(toIcs(items, { ...options, withValues: true })).toContain("R$ 900.00");
  });

  it("escapa o texto, põe lembrete só no que se paga e dobra linhas longas", () => {
    const text = toIcs(items, { ...options, withValues: true });

    expect(text).toContain("Casa\\; carro\\, viagem");
    expect(text.match(/BEGIN:VALARM/g)).toHaveLength(1);
    const bytes = new TextEncoder();
    expect(text.split("\r\n").every((line) => bytes.encode(line).length <= 75)).toBe(true);
  });

  it("quebra de linha no nome não cria campo novo", () => {
    const hostile = [{ ...items[0], title: "Fatura\r\nATTENDEE:x@exemplo.com" }];

    const text = toIcs(hostile, { ...options, withValues: false });

    expect(text).not.toContain("\r\nATTENDEE");
  });
});

describe("vencimentos", () => {
  const holding = (id: string, maturity_date: string | null, closed = false) => ({
    id,
    name: `CDB ${id}`,
    currency: "BRL" as const,
    current_value: "1000.00",
    closed,
    maturity_date,
  });

  it("entra o que tem data e valor; o que passou e continua aberto fica em atrasados", () => {
    const agenda = buildAgenda(
      sources({
        holdings: [
          holding("a", "2026-12-20"),
          holding("b", "2026-11-01"),
          holding("c", "2026-11-01", true),
          holding("d", null),
        ],
      }),
      TODAY,
      60,
    );

    expect(agenda.upcoming.map((i) => i.title)).toEqual(["CDB a"]);
    expect(agenda.overdue.map((i) => i.title)).toEqual(["CDB b"]);
  });

  it("com projeção na curva, mostra o valor estimado no vencimento, bruto e antes do IR", () => {
    const projected = {
      ...holding("a", "2026-12-20"),
      projection: { value_today: "1010.00", at_maturity: "1020.55", annual_pct: "12.00" },
    };
    const [item] = buildAgenda(sources({ holdings: [projected] }), TODAY, 60).upcoming;

    expect([item.amount, item.estimated, item.note]).toEqual([
      "1020.55",
      true,
      "estimativa bruta, antes do IR",
    ]);
    const [plain] = buildAgenda(
      sources({ holdings: [holding("b", "2026-12-20")] }),
      TODAY,
      60,
    ).upcoming;
    expect([plain.amount, plain.note]).toEqual(["1000.00", "último saldo informado"]);
  });
});

describe("settlesEarlier", () => {
  it("só uma fatura com compras e quitada prova que não há dívida anterior", () => {
    expect(settlesEarlier({ total: "100.00", paid: "100.00" })).toBe(true);
    expect(settlesEarlier({ total: "100.00", paid: "40.00" })).toBe(false);
    expect(settlesEarlier({ total: "0.00", paid: "0.00" })).toBe(false);
  });
});

describe("aluguel na agenda", () => {
  it("o prazo de um contrato aberto entra como vencimento, com o ativo no título", () => {
    const agenda = buildAgenda(
      sources({
        lending: [
          {
            id: "l1",
            ticker: "AAAA3",
            lender: true,
            due_on: "2026-12-20",
            contract_value: "500.00",
          },
        ],
      }),
      TODAY,
      60,
    );

    expect(agenda.upcoming.map((i) => [i.kind, i.title, i.amount])).toEqual([
      ["maturity", "Aluguel de AAAA3 (emprestado)", "500.00"],
    ]);
  });
});

describe("nextDays", () => {
  const item = (id: string, date: string): AgendaItem => ({
    id,
    kind: "invoice",
    date,
    title: id,
    amount: "10.00",
    currency: "BRL",
    estimated: false,
  });

  it("soma as cobranças da mesma pessoa e dá o total de tudo", () => {
    const debt = (id: string, who: string, amount: string): AgendaItem => ({
      ...item(id, "2026-12-08"),
      kind: "receivable",
      title: `Cobrar ${who}`,
      who,
      amount,
      incoming: true,
    });
    const result = nextDays({
      overdue: [],
      upcoming: [debt("a", "Ana", "10.00"), debt("b", "Bia", "5.00"), debt("c", "Ana", "2.50")],
    });

    expect(result.items.map((i) => [i.title, i.amount, i.parts?.length])).toEqual([
      ["Cobrar Ana", "12.50", 2],
      ["Cobrar Bia", "5.00", undefined],
    ]);
    expect(result.items[0].parts?.map((p) => p.amount)).toEqual(["10.00", "2.50"]);
    expect(result.totals).toEqual([{ currency: "BRL", incoming: "17.50", outgoing: "0.00" }]);
  });

  it("puts what is overdue first, marked, then the coming days", () => {
    const result = nextDays({
      overdue: [item("a", "2026-12-01")],
      upcoming: [item("b", "2026-12-12")],
    });

    expect(result.items.map((i) => [i.id, i.overdue])).toEqual([
      ["a", true],
      ["b", false],
    ]);
    expect(result.more).toBe(0);
  });

  it("shows at most the limit and counts the rest", () => {
    const upcoming = ["1", "2", "3", "4", "5", "6"].map((d) => item(d, `2026-12-1${d}`));

    const result = nextDays({ overdue: [], upcoming }, 4);

    expect(result.items).toHaveLength(4);
    expect(result.more).toBe(2);
  });
});

describe("groupAgenda", () => {
  const item = (
    id: string,
    date: string,
    kind: AgendaItem["kind"],
    amount: string,
    currency: "BRL" | "USD" = "BRL",
  ): AgendaItem => ({
    id,
    kind,
    date,
    title: id,
    amount,
    currency,
    estimated: false,
  });

  // 2026-12-09 é uma quarta: a semana vai até o domingo, 13.
  const today = "2026-12-09";

  it("separa hoje, o resto da semana, o resto do mês e depois, sem grupo vazio", () => {
    const groups = groupAgenda(
      [
        item("a", "2026-12-09", "darf", "10.00"),
        item("b", "2026-12-13", "income", "5.00"),
        item("c", "2026-12-14", "invoice", "20.00"),
        item("d", "2027-01-02", "income", "7.00"),
      ],
      today,
    );
    expect(groups.map((g) => [g.label, g.items.map((i) => i.id)])).toEqual([
      ["Hoje", ["a"]],
      ["Esta semana", ["b"]],
      ["Este mês", ["c"]],
      ["Depois", ["d"]],
    ]);
  });

  it("soma o que entra e o que sai por moeda", () => {
    const [group] = groupAgenda(
      [
        item("a", "2026-12-10", "darf", "10.50"),
        item("b", "2026-12-11", "invoice", "20.00"),
        item("c", "2026-12-12", "income", "5.25"),
        item("d", "2026-12-12", "maturity", "1.00", "USD"),
      ],
      today,
    );
    expect(group.totals).toEqual([
      { currency: "BRL", incoming: "5.25", outgoing: "30.50" },
      { currency: "USD", incoming: "1.00", outgoing: "0.00" },
    ]);
  });

  it("no domingo, a semana acaba hoje e o resto vai para o mês", () => {
    const groups = groupAgenda([item("a", "2026-12-14", "darf", "1.00")], "2026-12-13");
    expect(groups.map((g) => g.label)).toEqual(["Este mês"]);
  });

  it("na virada do ano, a semana cruza para janeiro e o resto vai para depois", () => {
    // 30/12/2026 é uma quarta: a semana vai até domingo, 03/01/2027.
    const groups = groupAgenda(
      [
        item("a", "2026-12-31", "darf", "1.00"),
        item("b", "2027-01-02", "income", "2.00"),
        item("c", "2027-01-05", "invoice", "3.00"),
      ],
      "2026-12-30",
    );
    expect(groups.map((g) => [g.label, g.items.map((i) => i.id)])).toEqual([
      ["Esta semana", ["a", "b"]],
      ["Depois", ["c"]],
    ]);
  });

  it("em 31/12, o que vence hoje fica em Hoje e 01/01 já é a semana", () => {
    const groups = groupAgenda(
      [item("a", "2026-12-31", "darf", "1.00"), item("b", "2027-01-01", "income", "2.00")],
      "2026-12-31",
    );
    expect(groups.map((g) => [g.label, g.items.map((i) => i.id)])).toEqual([
      ["Hoje", ["a"]],
      ["Esta semana", ["b"]],
    ]);
  });

  it("sem nada, nenhum grupo", () => {
    expect(groupAgenda([], today)).toEqual([]);
  });

  it("marca o grupo que soma valor estimado", () => {
    const estimated = { ...item("e", "2026-12-10", "invoice", "50.00"), estimated: true };
    const [group] = groupAgenda([item("a", "2026-12-10", "darf", "10.00"), estimated], today);
    expect(group.estimated).toBe(true);
    const [plain] = groupAgenda([item("a", "2026-12-10", "darf", "10.00")], today);
    expect(plain.estimated).toBe(false);
  });
});

describe("recorrentes na agenda", () => {
  const recurring = (id: string, date: string, amount: string, description = "Aluguel") => ({
    id,
    description,
    date,
    amount,
    currency: "BRL" as const,
  });

  it("entra o que o recorrente ainda vai lançar, com o sinal do modelo", () => {
    const agenda = buildAgenda(
      sources({
        recurring: [
          recurring("r1", "2026-12-10", "-1500.00"),
          recurring("r2", "2026-12-20", "4000.00", "Salário"),
        ],
      }),
      TODAY,
      60,
    );

    expect(agenda.upcoming.map((i) => [i.title, i.amount, isIncoming(i)])).toEqual([
      ["Aluguel", "1500.00", false],
      ["Salário", "4000.00", true],
    ]);
    const [first] = agenda.upcoming;
    expect(first.kind).toBe("recurring");
    expect(first.id).toBe("recurring-r1-2026-12-10");
    expect(first.estimated).toBe(true);
    expect(first.note).toBe("recorrente, ainda não lançado");
  });

  it("a data sempre entra no identificador: o mesmo modelo em dois meses são dois itens", () => {
    const agenda = buildAgenda(
      sources({
        recurring: [
          recurring("r1", "2026-12-10", "-100.00"),
          recurring("r1", "2027-01-10", "-100.00"),
        ],
      }),
      TODAY,
      60,
    );

    expect(new Set(agenda.upcoming.map((i) => i.id)).size).toBe(2);
  });

  it("o que passou sem confirmar não vira vencido, e fora da janela não entra", () => {
    const agenda = buildAgenda(
      sources({
        recurring: [
          recurring("r1", "2026-12-01", "-100.00"),
          recurring("r2", "2027-03-10", "-100.00"),
        ],
      }),
      TODAY,
      60,
    );

    expect(agenda.overdue).toEqual([]);
    expect(agenda.upcoming).toEqual([]);
  });

  it("o que vence hoje entra em Hoje", () => {
    const agenda = buildAgenda(
      sources({ recurring: [recurring("r1", TODAY, "-100.00")] }),
      TODAY,
      60,
    );

    expect(groupAgenda(agenda.upcoming, TODAY).map((g) => g.label)).toEqual(["Hoje"]);
  });

  it("no total do grupo, o que entra e o que sai seguem o sinal, na moeda de cada conta", () => {
    const { upcoming } = buildAgenda(
      sources({
        invoices: [invoice("2026-12-10", "200.00")],
        recurring: [
          recurring("r1", "2026-12-10", "-1500.00"),
          recurring("r2", "2026-12-11", "4000.00", "Salário"),
          { ...recurring("r3", "2026-12-11", "-10.00", "Assinatura"), currency: "USD" as const },
        ],
      }),
      TODAY,
      60,
    );

    const [group] = groupAgenda(upcoming, TODAY);

    expect(group.totals).toEqual([
      { currency: "BRL", incoming: "4000.00", outgoing: "1700.00" },
      { currency: "USD", incoming: "0.00", outgoing: "10.00" },
    ]);
    expect(group.estimated).toBe(true);
  });

  it("aceita valor sem casas decimais e o zero não é entrada", () => {
    const { upcoming } = buildAgenda(
      sources({
        recurring: [
          recurring("r1", "2026-12-10", "-30"),
          recurring("r2", "2026-12-11", "0.00", "Zerado"),
        ],
      }),
      TODAY,
      60,
    );

    expect(upcoming.map((i) => [i.title, i.amount, isIncoming(i)])).toEqual([
      ["Aluguel", "30", false],
      ["Zerado", "0.00", false],
    ]);
  });

  describe("no arquivo de calendário", () => {
    const options = {
      stamp: "2026-12-05T12:00:00.000Z",
      format: (a: string) => `R$ ${a}`,
      withValues: false,
    };
    const { upcoming } = buildAgenda(
      sources({
        recurring: [
          recurring("r1", "2026-12-10", "-1500.00"),
          recurring("r2", "2026-12-20", "4000.00", "Salário"),
        ],
      }),
      TODAY,
      60,
    );

    it("a saída avisa na véspera e a entrada só aparece no dia", () => {
      const text = toIcs(upcoming, options);

      expect(text.match(/BEGIN:VALARM/g)).toHaveLength(1);
      expect(text).toContain("SUMMARY:Aluguel vence (recorrente)");
      expect(text).toContain("SUMMARY:Salário (recorrente)");
    });

    it("sem pedir, nenhum valor sai", () => {
      expect(toIcs(upcoming, options)).not.toContain("1500");
      expect(toIcs(upcoming, { ...options, withValues: true })).toContain("R$ 1500.00");
    });
  });
});

describe("datas do imposto de renda", () => {
  const dates = {
    statements_due: "2027-02-26",
    return_year: 2027,
    window: null,
    previous: { year: 2026, start: "2026-03-23", end: "2026-05-29" },
    pension_last_day: "2026-12-30",
    sources: [],
  };

  it("entra sem valor e não mexe nos totais nem vira vencido", () => {
    const { upcoming, overdue } = buildAgenda(
      sources({ yearDates: dates, darfs: [darf("2027-01", "2027-02-26")] }),
      "2027-02-20",
      60,
    );
    expect(upcoming.map((i) => [i.kind, i.amount])).toEqual([
      ["darf", "150.00"],
      ["tax", null],
    ]);
    expect(groupAgenda(upcoming, "2027-02-20")[0].totals).toEqual([
      { currency: "BRL", incoming: "0.00", outgoing: "150.00" },
    ]);
    expect(overdue).toEqual([]);
    expect(buildAgenda(sources({ yearDates: dates }), "2027-03-01", 60).overdue).toEqual([]);
  });

  it("a declaração só entra quando a Receita divulga o período", () => {
    const window = { year: 2027, start: "2027-03-22", end: "2027-05-31" };
    const { upcoming } = buildAgenda(
      sources({ yearDates: { ...dates, window } }),
      "2027-03-20",
      90,
    );
    expect(upcoming.map((i) => i.title)).toEqual([
      "Começa a entrega do IRPF 2027",
      "Último dia para entregar o IRPF 2027",
    ]);
  });

  it("no arquivo de calendário, não leva valor mesmo quando a pessoa pede", () => {
    const { upcoming } = buildAgenda(sources({ yearDates: dates }), "2027-02-20", 60);
    const file = toIcs(upcoming, {
      stamp: "2027-02-20T10:00:00.000Z",
      withValues: true,
      format: (amount) => `R$ ${amount}`,
    }).replace(/\r\n /g, "");
    expect(file).toContain("SUMMARY:Prazo para você receber os informes de rendimentos\r\n");
    expect(file).not.toContain("R$");
  });
});
