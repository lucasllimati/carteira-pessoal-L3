/**
 * Tabela do cadastro dos ativos: uma linha por posição aberta da moeda, com o valor
 * investido, a % da carteira e o que falta cadastrar. Setor e segmento valem para todo
 * ativo; gestora e administrador, só para fundos (FIIs, ETFs, fundos). Filtros por
 * classe, busca e "só o que falta"; ordem por valor, por código ou pelo que mais falta.
 */

import type { AssetClass, AssetProfile, Position } from "./api";
import { sumMoney } from "./decimal";
import { FUND_CLASSES, sharePercent } from "./distribution";
import type { CurrencyCode } from "./format";

export type Missing = "setor" | "segmento" | "gestora" | "administrador";
export type TableSort = "valor" | "ativo" | "faltando";

export type TableRow = {
  ticker: string;
  assetClass: AssetClass;
  amount: string;
  percent: number;
  sector: string | null;
  segment: string | null;
  manager: string | null;
  administrator: string | null;
  region: "nacional" | "internacional";
  regionAuto: boolean;
  /** Gestora e administrador fazem sentido (fundos). */
  fundFields: boolean;
  missing: Missing[];
};

export function profileRows({
  positions,
  profiles,
  currency,
  assetClass = null,
  search = "",
  onlyMissing = false,
  sort = "valor",
}: {
  positions: Pick<Position, "ticker" | "total_cost" | "currency" | "asset_class">[];
  profiles: AssetProfile[];
  currency: CurrencyCode;
  assetClass?: AssetClass | null;
  search?: string;
  onlyMissing?: boolean;
  sort?: TableSort;
}): TableRow[] {
  // A % é sobre o que o filtro de classe mostra (como a lista do gráfico): só FIIs = % nos FIIs.
  const inCurrency = positions.filter(
    (p) => p.currency === currency && (!assetClass || p.asset_class === assetClass),
  );
  const total = sumMoney(inCurrency.map((p) => p.total_cost));
  const byTicker = new Map(profiles.map((item) => [item.ticker, item]));
  const query = search.trim().toUpperCase();
  const rows = inCurrency
    .filter((p) => !query || p.ticker.includes(query))
    .map((p): TableRow => {
      const item = byTicker.get(p.ticker);
      const fundFields = FUND_CLASSES.includes(p.asset_class);
      const missing: Missing[] = [];
      if (!item?.sector) missing.push("setor");
      if (!item?.segment) missing.push("segmento");
      if (fundFields && !item?.manager) missing.push("gestora");
      if (fundFields && !item?.administrator) missing.push("administrador");
      return {
        ticker: p.ticker,
        assetClass: p.asset_class,
        amount: p.total_cost,
        percent: sharePercent(p.total_cost, total),
        sector: item?.sector ?? null,
        segment: item?.segment ?? null,
        manager: item?.manager ?? null,
        administrator: item?.administrator ?? null,
        region: item?.region ?? "nacional",
        regionAuto: item?.region_auto ?? true,
        fundFields,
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
