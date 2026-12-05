/** Notas de aluguel: as frases sobre o que um envio gravou e o que ficou de fora. */
import type { LendingSaved } from "@/lib/api";

export function savedMessage(result: LendingSaved): string {
  const { saved, repeated } = result;
  const added =
    saved === 0
      ? "Nada novo."
      : saved === 1
        ? "1 contrato gravado."
        : `${saved} contratos gravados.`;
  if (repeated === 0) return added;
  return `${added} ${repeated === 1 ? "1 já estava gravado." : `${repeated} já estavam gravados.`}`;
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
