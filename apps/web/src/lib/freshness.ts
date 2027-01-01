/** "Tudo em dia?": quando cada fonte foi lida pela última vez e o que fazer com a que parou. */
import type {
  BackupStatus,
  BankLink,
  FinanceAccount,
  FinanceImport,
  Holding,
  ImportSummary,
  Position,
} from "./api";
import { backupWarning } from "./backup";
import { problemText } from "./banks";
import { formatDate } from "./format";
import { STALE_AFTER_DAYS } from "./holdings";
import { count } from "./plural";

export type Freshness = {
  id: string;
  label: string;
  /** `null` = nada para conferir (fonte não usada). */
  ok: boolean | null;
  detail: string;
  action: { label: string; href: string } | null;
};

const DAY = 86_400_000;
const STATEMENT_DAYS = 35; // um extrato por mês, com folga
const QUOTE_DAYS = 5; // fim de semana prolongado
const BALANCE_DAYS = STALE_AFTER_DAYS; // o mesmo prazo do aviso da Renda fixa

const daysSince = (iso: string, now: Date) =>
  Math.floor((now.getTime() - new Date(iso).getTime()) / DAY);
const latest = (dates: string[]) => dates.reduce((a, b) => (a > b ? a : b));
const day = (iso: string) => formatDate(iso.slice(0, 10));

export function banksCheck(links: BankLink[], now: Date): Freshness {
  const broken = links.filter(
    (link) => link.status === "renew" || daysSince(link.synced_at, now) > QUOTE_DAYS,
  );
  const base = { id: "bancos", label: "Bancos pelo Open Finance" };
  const href = "/financas?aba=bancos";
  if (links.length === 0)
    return {
      ...base,
      ok: null,
      detail: "Nenhum banco ligado.",
      action: { label: "Ligar um banco", href },
    };
  if (broken.length === 0)
    return {
      ...base,
      ok: true,
      detail: `Última leitura em ${day(latest(links.map((l) => l.synced_at)))}.`,
      action: null,
    };
  const [first] = broken;
  return {
    ...base,
    ok: false,
    detail: `${first.bank}: ${problemText(first.status) ?? `sem leitura desde ${day(first.synced_at)}.`}`,
    action: { label: "Ver os bancos", href },
  };
}

/** Só as contas sem Open Finance: as ligadas já estão em `banksCheck`. */
export function statementCheck(
  accounts: FinanceAccount[],
  links: BankLink[],
  imports: FinanceImport[],
  now: Date,
): Freshness {
  const linked = new Set(links.map((link) => link.account_id));
  const base = { id: "extratos", label: "Extratos importados" };
  const last = new Map<string, string>();
  for (const item of imports) {
    const before = last.get(item.account_id);
    if (!before || item.created_at > before) last.set(item.account_id, item.created_at);
  }
  // Conta que nunca teve arquivo é digitada: não há o que cobrar.
  const used = accounts.filter((a) => !a.archived && !linked.has(a.id) && last.has(a.id));
  if (used.length === 0)
    return { ...base, ok: null, detail: "Nenhuma conta depende de arquivo.", action: null };
  const old = used.filter((a) => daysSince(last.get(a.id) as string, now) > STATEMENT_DAYS);
  if (old.length === 0)
    return {
      ...base,
      ok: true,
      detail: `Último arquivo em ${day(latest(used.map((a) => last.get(a.id) as string)))}.`,
      action: null,
    };
  return {
    ...base,
    ok: false,
    detail: `Sem extrato há mais de um mês: ${old.map((a) => a.name).join(", ")}.`,
    action: { label: "Importar extrato", href: "/financas?aba=importar" },
  };
}

export function investmentsCheck(imports: ImportSummary[], now: Date): Freshness {
  const base = { id: "investimentos", label: "Compras e vendas importadas" };
  if (imports.length === 0)
    return { ...base, ok: null, detail: "Nenhum arquivo da B3 ou da corretora.", action: null };
  const last = latest(imports.map((item) => item.created_at));
  const old = daysSince(last, now) > STATEMENT_DAYS;
  return {
    ...base,
    ok: !old,
    detail: `Último arquivo em ${day(last)}.${old ? " Se comprou ou vendeu depois disso, importe de novo." : ""}`,
    action: old ? { label: "Importar", href: "/importar" } : null,
  };
}

export function quotesCheck(positions: Position[], on: boolean, now: Date): Freshness {
  const base = { id: "cotacoes", label: "Cotações" };
  if (positions.length === 0)
    return { ...base, ok: null, detail: "Nenhum ativo na bolsa.", action: null };
  if (!on)
    return { ...base, ok: null, detail: "Desligadas: os valores são os de custo.", action: null };
  const old = positions.filter(
    (p) => p.quote_as_of === null || daysSince(p.quote_as_of, now) > QUOTE_DAYS,
  );
  if (old.length === 0)
    return {
      ...base,
      ok: true,
      detail: `Última em ${day(latest(positions.map((p) => p.quote_as_of as string)))}.`,
      action: null,
    };
  const names = old.slice(0, 5).map((p) => p.ticker);
  return {
    ...base,
    ok: false,
    detail: `${count(old.length, "ativo")} sem cotação recente: ${names.join(", ")}${old.length > names.length ? " e outros" : ""}.`,
    action: { label: "Ver as posições", href: "/carteira" },
  };
}

export function holdingsCheck(holdings: Holding[], now: Date): Freshness {
  const base = { id: "saldos", label: "Saldos da renda fixa e dos fundos" };
  const open = holdings.filter((h) => !h.closed);
  if (open.length === 0)
    return { ...base, ok: null, detail: "Nenhum investimento com saldo informado.", action: null };
  const old = open.filter((h) =>
    // Com indexador, o app estima o valor pela taxa: não ter saldo informado não é atraso.
    h.as_of === null ? !h.indexer : daysSince(h.as_of, now) > BALANCE_DAYS,
  );
  if (old.length === 0)
    return {
      ...base,
      ok: true,
      detail: `Todos atualizados há menos de ${BALANCE_DAYS} dias.`,
      action: null,
    };
  return {
    ...base,
    ok: false,
    detail: `${count(old.length, "investimento")} sem saldo novo há mais de ${BALANCE_DAYS} dias.`,
    action: { label: "Atualizar os saldos", href: "/renda-fixa?saldos=1" },
  };
}

export function backupCheck(status: BackupStatus, now: Date): Freshness {
  const base = { id: "backup", label: "Cópia de segurança" };
  if (!status.configured)
    return { ...base, ok: false, detail: "O backup não está configurado.", action: null };
  const warning = backupWarning(status, now);
  if (warning) return { ...base, ok: false, detail: warning, action: null };
  return {
    ...base,
    ok: true,
    detail: `Última em ${day(status.last_at as string)}.`,
    action: null,
  };
}

/** O que resolver primeiro, depois o que está certo e, por fim, o que não é usado. */
export function ordered(items: Freshness[]): Freshness[] {
  const rank = (item: Freshness) => (item.ok === false ? 0 : item.ok ? 1 : 2);
  return [...items].sort((a, b) => rank(a) - rank(b));
}
