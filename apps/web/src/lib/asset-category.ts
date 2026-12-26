/**
 * Categorias da pessoa para os ativos: nome livre, que só agrupa a distribuição (o imposto e
 * as metas seguem a classe). Não há lista guardada: uma categoria existe enquanto algum ativo
 * a usa. As sugestões são as que já existem e alguns nomes comuns.
 */

import type { AssetProfile } from "./api";

export const MAX_CATEGORY = 40;

export const COMMON_CATEGORIES = [
  "Crescimento",
  "Dividendos",
  "Proteção",
  "Renda fixa no exterior",
  "Reserva em dólar",
];

/** As da pessoa primeiro, depois as comuns que ela ainda não usa. */
export function categoryOptions(items: Pick<AssetProfile, "category">[]): string[] {
  const own = [...new Set(items.flatMap((item) => item.category || []))].sort((a, b) =>
    a.localeCompare(b, "pt-BR"),
  );
  const used = new Set(own.map((name) => name.toLowerCase()));
  return [...own, ...COMMON_CATEGORIES.filter((name) => !used.has(name.toLowerCase()))];
}

/** O nome já usado em outros ativos, se a pessoa digitou o mesmo com outras maiúsculas (não
 * cria duas). `others` sem os ativos editados: senão, corrigir a grafia não teria efeito. */
export function sameCategory(typed: string, others: Pick<AssetProfile, "category">[]): string {
  const name = typed.trim().replace(/\s+/g, " ");
  const found = others.find((item) => item.category?.toLowerCase() === name.toLowerCase());
  return found?.category ?? name;
}
