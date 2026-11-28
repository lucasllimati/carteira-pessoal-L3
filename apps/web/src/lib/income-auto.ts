/** Proventos automáticos (estimados dos anúncios públicos da B3): texto do resumo. */

export type AutoSyncResult = {
  created: number;
  already: number;
  without_position: number;
  ignored: number;
  failed: string[];
};

function list(codes: string[]): string {
  return codes.length <= 1 ? codes.join("") : `${codes.slice(0, -1).join(", ")} e ${codes.at(-1)}`;
}

/** O que a busca fez, em uma ou duas frases (sem jargão). */
export function syncMessage(result: AutoSyncResult): string {
  const parts = [
    result.created === 0
      ? "Nenhum provento novo."
      : result.created === 1
        ? "1 provento estimado adicionado."
        : `${result.created} proventos estimados adicionados.`,
  ];
  if (result.already > 0) {
    parts.push(
      result.already === 1
        ? "1 já estava na carteira."
        : `${result.already} já estavam na carteira.`,
    );
  }
  if (result.failed.length > 0) {
    parts.push(
      `Não consegui buscar ${list(result.failed)} na B3 agora; tente mais tarde ou importe o Excel de Movimentação.`,
    );
  }
  return parts.join(" ");
}
