/** Notas de aluguel: as frases sobre o que um envio gravou e o que ficou de fora. */
import type { LendingSaved } from "@/lib/api";

export function savedMessage(result: LendingSaved): string {
  const { saved, repeated } = result;
  const unread = result.files.filter((file) => file.error).length;
  const left =
    unread === 0
      ? ""
      : unread === 1
        ? "1 arquivo não foi lido."
        : `${unread} arquivos não foram lidos.`;
  // Sem nada lido, "nada novo" daria a entender que as notas já estavam lá.
  if (saved === 0 && repeated === 0 && left) return left;
  const added =
    saved === 0
      ? "Nada novo."
      : saved === 1
        ? "1 contrato gravado."
        : `${saved} contratos gravados.`;
  const known =
    repeated === 0
      ? ""
      : repeated === 1
        ? "1 já estava gravado."
        : `${repeated} já estavam gravados.`;
  return [added, known, left].filter(Boolean).join(" ");
}

export function fileProblems(result: LendingSaved, names: string[]): string[] {
  return result.files.flatMap((file, index) =>
    file.error ? [`${names[index] ?? "arquivo"}: ${file.error}`] : [],
  );
}

export function sheetNotes(result: LendingSaved, names: string[]): string[] {
  return [...result.errors, ...result.warnings].map(
    (item) => `${names[item.file] ?? "arquivo"}, folha ${item.line}: ${item.message}`,
  );
}
