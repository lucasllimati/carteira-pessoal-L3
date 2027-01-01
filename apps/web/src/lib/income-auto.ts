/** Proventos automáticos (estimados dos anúncios públicos da B3): texto do resumo. */

export type AutoSyncResult = {
  created: number;
  updated: number;
  removed: number;
  already: number;
  without_position: number;
  upcoming: number;
  ignored: number;
  /** Proventos do extrato que ganharam a data com do anúncio. */
  dated?: number;
  failed: string[];
};

function list(codes: string[]): string {
  return codes.length <= 1 ? codes.join("") : `${codes.slice(0, -1).join(", ")} e ${codes.at(-1)}`;
}

/** Muitos códigos viram a conta deles: a lista inteira não cabe num aviso. */
const MAX_CODES = 5;
const missing = (codes: string[]) =>
  codes.length <= MAX_CODES ? list(codes) : `${codes.length} ativos`;

function count(n: number, one: string, many: string): string {
  return n === 1 ? `1 ${one}` : `${n} ${many}`;
}

/** O que a busca fez, em poucas frases curtas (sem jargão). */
export function syncMessage(result: AutoSyncResult): string {
  const parts: string[] = [];
  if (result.created > 0) {
    parts.push(
      `${count(result.created, "provento estimado adicionado", "proventos estimados adicionados")}.`,
    );
  }
  if (result.updated > 0) {
    parts.push(
      `${count(result.updated, "estimado atualizado", "estimados atualizados")} pela quantidade na data com.`,
    );
  }
  if (result.removed > 0) {
    parts.push(
      `${count(result.removed, "estimado removido", "estimados removidos")}: o anúncio mudou, o valor real chegou ou não havia posição.`,
    );
  }
  if (parts.length === 0) parts.push("Nenhum provento novo.");
  if ((result.dated ?? 0) > 0) {
    parts.push(
      `${count(result.dated ?? 0, "provento do extrato ganhou", "proventos do extrato ganharam")} a data com da B3: a conferência de quantidade passa a usar essa data.`,
    );
  }
  if (result.already > 0) {
    parts.push(
      result.already === 1
        ? "1 já estava na carteira."
        : `${result.already} já estavam na carteira.`,
    );
  }
  if (result.without_position > 0) {
    parts.push(
      `${count(result.without_position, "anúncio ficou", "anúncios ficaram")} de fora porque você não tinha o ativo na data com.`,
    );
  }
  if (result.upcoming > 0) {
    parts.push(
      `${count(result.upcoming, "anúncio tem", "anúncios têm")} a data com ainda por vir: veja na agenda e busque de novo depois dela.`,
    );
  }
  if (result.failed.length > 0) {
    parts.push(
      `A B3 não respondeu para ${missing(result.failed)} agora. Tente mais tarde ou importe o Excel de Movimentação.`,
    );
  }
  return parts.join(" ");
}
