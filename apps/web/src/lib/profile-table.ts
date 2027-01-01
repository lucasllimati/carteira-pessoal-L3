/**
 * Tabela do cadastro dos ativos: uma linha por posição aberta da moeda, com o valor
 * investido, a % da carteira e o que falta cadastrar. Setor e segmento valem para todo
 * ativo; gestora, só para fundos (FIIs, ETFs, fundos), e administrador, só para os fundos
 * brasileiros. `missingFields` é a mesma regra para o editor e a busca automática. Filtros por
 * classe, busca e "só o que falta"; ordem por valor, por código ou pelo que mais falta.
 */

import type { AssetClass, AssetProfile, Position } from "./api";
import { classNameOf } from "./class-key";
import { convertMoney, sumMoney } from "./decimal";
import { fieldApplies, sharePercent } from "./distribution";
import type { CurrencyCode } from "./format";

export type Missing = "setor" | "segmento" | "gestora" | "administrador";
export type TableSort = "valor" | "ativo" | "faltando";

export type TableRow = {
  ticker: string;
  assetClass: AssetClass;
  /** O nome da classe, também o das criadas pela pessoa. */
  className: string;
  currency: CurrencyCode;
  /** Só acompanhado: sem valor e fora da %. */
  watched: boolean;
  amount: string;
  percent: number;
  sector: string | null;
  segment: string | null;
  /** Opcional: nunca conta como "falta". */
  category: string | null;
  manager: string | null;
  administrator: string | null;
  region: "nacional" | "internacional";
  regionAuto: boolean;
  /** Gestora faz sentido (fundos). */
  fundFields: boolean;
  /** Administrador faz sentido (fundos brasileiros). */
  administered: boolean;
  missing: Missing[];
};

type ProfileFields = Pick<AssetProfile, "sector" | "segment" | "manager" | "administrator">;

/** O que falta cadastrar num ativo da classe (gestora e administrador só onde valem). */
export function missingFields(assetClass: AssetClass, item: ProfileFields | undefined): Missing[] {
  const missing: Missing[] = [];
  if (!item?.sector) missing.push("setor");
  if (!item?.segment) missing.push("segmento");
  if (fieldApplies(assetClass, "manager") && !item?.manager) missing.push("gestora");
  if (fieldApplies(assetClass, "administrator") && !item?.administrator) {
    missing.push("administrador");
  }
  return missing;
}

export function profileRows({
  positions,
  profiles,
  currency,
  rate = null,
  assetClass = null,
  search = "",
  onlyMissing = false,
  sort = "valor",
}: {
  positions: (Pick<Position, "ticker" | "total_cost" | "currency" | "asset_class"> &
    Partial<Pick<Position, "custom_class">>)[];
  profiles: AssetProfile[];
  currency: CurrencyCode;
  /** "Tudo": as duas moedas, com a % sobre a soma em reais por esta cotação. */
  rate?: string | null;
  assetClass?: AssetClass | null;
  search?: string;
  onlyMissing?: boolean;
  sort?: TableSort;
}): TableRow[] {
  // A % é sobre o que o filtro de classe mostra (como a lista do gráfico): só FIIs = % nos FIIs.
  const inCurrency = positions.filter(
    (p) =>
      (rate !== null || p.currency === currency) && (!assetClass || p.asset_class === assetClass),
  );
  const cost = (p: { total_cost: string; currency: CurrencyCode }) =>
    rate !== null && p.currency === "USD" ? convertMoney(p.total_cost, rate) : p.total_cost;
  const total = sumMoney(inCurrency.map(cost));
  const byTicker = new Map(profiles.map((item) => [item.ticker, item]));
  const query = search.trim().toUpperCase();
  const currencies = new Set(positions.map((p) => p.currency));
  const held = new Set(positions.map((p) => p.ticker));
  // O acompanhado tem o mesmo cadastro; numa moeda que a pessoa não tem, não há filtro para ele.
  const followed = profiles
    .filter(
      (p) =>
        p.watched &&
        !held.has(p.ticker) &&
        (rate !== null || p.currency === currency || !currencies.has(p.currency)) &&
        (!assetClass || p.asset_class === assetClass),
    )
    .map((p) => ({ ...p, total_cost: "0.00", custom_class: null }));
  const rows = [...inCurrency, ...followed]
    .filter((p) => !query || p.ticker.includes(query))
    .map((p): TableRow => {
      const item = byTicker.get(p.ticker);
      const missing = missingFields(p.asset_class, item);
      return {
        ticker: p.ticker,
        assetClass: p.asset_class,
        className: classNameOf(p),
        currency: p.currency,
        watched: !held.has(p.ticker),
        amount: p.total_cost,
        percent: sharePercent(cost(p), total),
        sector: item?.sector ?? null,
        segment: item?.segment ?? null,
        category: item?.category ?? null,
        manager: item?.manager ?? null,
        administrator: item?.administrator ?? null,
        region: item?.region ?? "nacional",
        regionAuto: item?.region_auto ?? true,
        fundFields: fieldApplies(p.asset_class, "manager"),
        administered: fieldApplies(p.asset_class, "administrator"),
        missing,
      };
    })
    .filter((row) => !onlyMissing || row.missing.length > 0);
  const byValue = (a: TableRow, b: TableRow) => b.percent - a.percent;
  const byCode = (a: TableRow, b: TableRow) => a.ticker.localeCompare(b.ticker, "pt-BR");
  return rows.sort(
    sort === "ativo"
      ? byCode
      : sort === "faltando"
        ? (a, b) => b.missing.length - a.missing.length || byCode(a, b)
        : (a, b) => byValue(a, b) || byCode(a, b),
  );
}
