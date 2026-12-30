/**
 * Cobertura do FGC sobre o que está na renda fixa e nas contas. Regra conferida em
 * 2026-12-05 em https://fgc.org.br/sobre-garantia-fgc:
 * - até R$ 250 mil por CPF e por instituição ou conglomerado;
 * - teto de R$ 1 milhão em um período de quatro anos;
 * - garantidos: conta, poupança, CDB, RDB, LCI, LCD, LCA, LH, LC, conta salário e certas
 *   operações compromissadas; fora: Tesouro, fundos, CRI, CRA, debêntures, LF, LI, LIG,
 *   capitalização e depósitos no exterior.
 * O app não sabe quais bancos são do mesmo conglomerado nem o produto de um nome que não
 * reconhece: nesses casos mostra "a conferir" em vez de chutar. Contas em `BigInt`.
 */
import type { AssetClass } from "./api";
import { fromCents, toCents } from "./decimal";
import type { CurrencyCode } from "./format";

export const FGC_SOURCE = "https://fgc.org.br/sobre-garantia-fgc";
export const FGC_LIMIT = "250000.00";
export const FGC_CEILING = "1000000.00";
/** A partir de quanto do limite o banco já merece um aviso de "perto". */
export const NEAR_PCT = BigInt(90);

export type FgcProduct = "covered" | "not_covered" | "unknown";

type HoldingLike = {
  name: string;
  current_value: string;
  asset_class: AssetClass;
  currency: CurrencyCode;
  closed: boolean;
  /** Caixinha: o banco vem do cadastro, não do nome. */
  is_box?: boolean;
  institution?: string | null;
  rate_label?: string | null;
  description?: string | null;
};

type AccountLike = {
  name: string;
  institution: string;
  kind: string;
  balance: string;
  currency: CurrencyCode;
  archived: boolean;
};

export type FgcItem = { label: string; value: string };

export type FgcGroup = {
  issuer: string;
  total: string;
  /** O que passa dos R$ 250 mil. */
  excess: string;
  /** Ainda dentro do limite, mas a 90% ou mais dele. */
  near: boolean;
  items: FgcItem[];
};

// Só bancos: conta de corretora ou de pagamento não é depósito garantido por si só.
const BANKS: Record<string, string> = {
  inter: "Inter",
  bradesco: "Bradesco",
  itau: "Itaú",
  caixa: "Caixa",
};

const ZERO = BigInt(0);

const plain = (text: string) => text.normalize("NFD").replace(/[̀-ͯ]/g, "").toUpperCase().trim();

const COVERED = /^(CDB|RDB|LCI|LCA|LCD|LH|LC)\b|\bPOUPANCA\b/;
const OUTSIDE = /^(TESOURO|DEBENTURES?|DEB|CRI|CRA|LF|LFS|LIG|LI|FUNDO)\b/;

export function classifyProduct(name: string, assetClass: AssetClass): FgcProduct {
  if (assetClass === "tesouro" || assetClass === "fundos" || assetClass === "cripto") {
    return "not_covered";
  }
  const text = plain(name);
  if (OUTSIDE.test(text)) return "not_covered";
  return COVERED.test(text) ? "covered" : "unknown";
}

const FUND_WORDS = /\b(FUNDOS?|TESOURO|DEBENTURES?)\b/;

/**
 * A caixinha tem nome livre ("Viagem"), então o produto não sai do nome. O comum é o banco
 * guardar em RDB ou CDB, que têm garantia: conta assim, no banco do cadastro. Se o nome, a
 * taxa ou a descrição falam em fundo ou Tesouro, fica fora; sem banco no cadastro, a conferir.
 */
function classifyBox(box: HoldingLike): FgcProduct {
  const text = plain([box.name, box.rate_label, box.description].filter(Boolean).join(" "));
  if (box.asset_class !== "renda_fixa" || FUND_WORDS.test(text)) return "not_covered";
  return box.institution?.trim() ? "covered" : "unknown";
}

const LOOKS_LIKE_BANK = /\b(BANCO|BCO|FINANCEIRA|S\/A|S\.A\.?|CAIXA)(\s|$)/;

const SECURITY_CODE = /^(?=.*\d)[A-Z0-9]{5,}$/;
const NO_NUMBERS = /^[^0-9%]+$/;

/** O trecho que parece banco; no formato da B3 ("CDB - código - emissor"), o último,
 * mesmo sem "banco" no nome. Ano, taxa ou apelido no fim do nome não viram emissor. */
export function issuerOf(name: string): string | null {
  const parts = name.split(" - ").map((part) => part.trim());
  const named = parts
    .slice(1)
    .reverse()
    .find((part) => LOOKS_LIKE_BANK.test(plain(part)));
  if (named) return named;
  const [, code, last] = parts;
  return parts.length === 3 && SECURITY_CODE.test(plain(code)) && NO_NUMBERS.test(last)
    ? last
    : null;
}

// O mesmo banco pelo nome completo e pelo nome da conta.
const ALIASES: [RegExp, string][] = [
  [/^ITAU( UNIBANCO)?( HOLDING)?$/, "ITAU"],
  [/^CAIXA( ECONOMICA)?( FEDERAL)?$/, "CAIXA"],
];

/** "Banco Exemplo S.A." e "BANCO EXEMPLO S/A" são o mesmo emissor. */
function issuerKey(issuer: string): string {
  const key = plain(issuer)
    .replace(/\bS[./ ]?A\.?(?=\s|$)/g, " ")
    .replace(/\b(BANCO|BCO)\b/g, " ")
    .replace(/[^A-Z0-9]+/g, " ")
    .trim();
  return ALIASES.find(([pattern]) => pattern.test(key))?.[1] ?? key;
}

const excessOver = (value: bigint) => {
  const over = value - toCents(FGC_LIMIT);
  return fromCents(over > ZERO ? over : ZERO);
};

export function fgcCoverage(holdings: HoldingLike[], accounts: AccountLike[]) {
  const groups = new Map<string, { issuer: string; items: FgcItem[] }>();
  const noIssuer: (FgcItem & { excess: string })[] = [];
  const unclear: FgcItem[] = [];
  let outside = ZERO;
  let boxes = 0;

  const add = (issuer: string, item: FgcItem) => {
    const key = issuerKey(issuer);
    const group = groups.get(key) ?? { issuer, items: [] };
    group.items.push(item);
    groups.set(key, group);
  };

  for (const holding of holdings) {
    const value = toCents(holding.current_value);
    if (holding.closed || holding.currency !== "BRL" || value <= ZERO) continue;
    const item = { label: holding.name, value: holding.current_value };
    const product = holding.is_box
      ? classifyBox(holding)
      : classifyProduct(holding.name, holding.asset_class);
    // Fora das caixinhas, o banco do cadastro pode ser só a corretora: vale o nome.
    const issuer = holding.is_box ? (holding.institution ?? null) : issuerOf(holding.name);
    if (holding.is_box && product === "covered") boxes += 1;
    if (product === "not_covered") outside += value;
    else if (product === "unknown") unclear.push(item);
    else if (issuer === null) noIssuer.push({ ...item, excess: excessOver(value) });
    else add(issuer, item);
  }
  for (const account of accounts) {
    if (account.archived || account.currency !== "BRL" || account.kind === "credit_card") continue;
    if (account.kind === "cash" || toCents(account.balance) <= ZERO) continue;
    const item = { label: account.name, value: account.balance };
    const bank = BANKS[account.institution];
    if (bank) add(bank, item);
    else unclear.push(item);
  }

  let protectedTotal = ZERO;
  const listed: FgcGroup[] = [...groups.values()]
    .map(({ issuer, items }) => {
      const total = items.reduce((sum, item) => sum + toCents(item.value), ZERO);
      const excess = excessOver(total);
      protectedTotal += total - toCents(excess);
      const near = toCents(excess) === ZERO && total * BigInt(100) >= toCents(FGC_LIMIT) * NEAR_PCT;
      return { issuer, total: fromCents(total), excess, near, items };
    })
    .sort((a, b) => Number(toCents(b.total) - toCents(a.total)));

  return {
    groups: listed,
    noIssuer,
    unclear,
    /** Quantas caixinhas entraram na soma como RDB ou CDB. */
    boxes,
    outside: fromCents(outside),
    protected: fromCents(protectedTotal),
    aboveCeiling: protectedTotal > toCents(FGC_CEILING),
  };
}
