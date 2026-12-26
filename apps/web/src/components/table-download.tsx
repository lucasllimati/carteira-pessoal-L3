"use client";

import { BTN_SECONDARY } from "@/components/ui";
import { todayIso } from "@/lib/forms";
import { saveFile } from "@/lib/save-file";
import { type Column, csvName, tableCsv } from "@/lib/table-csv";

/**
 * "Baixar planilha": as linhas que a tela mostra, com os filtros de agora e sem o corte do
 * "Mostrar mais". Com os valores ocultos fica desligado: o arquivo mostraria os números.
 */
export function TableDownload<T>({
  screen,
  what,
  columns,
  rows,
  hidden,
}: {
  /** Entra no nome do arquivo, sem acento: "posicoes". */
  screen: string;
  /** Para leitores de tela, quando há mais de um na página: "as posições". */
  what: string;
  columns: readonly Column<T>[];
  rows: readonly T[];
  hidden: boolean;
}) {
  if (rows.length === 0) return null;
  return (
    <button
      type="button"
      disabled={hidden}
      title={hidden ? "Mostre os valores para baixar" : "Só o que está na tela, com os filtros"}
      aria-label={`Baixar planilha com ${what}`}
      onClick={() =>
        saveFile({
          blob: new Blob([tableCsv(columns, rows)], { type: "text/csv;charset=utf-8" }),
          fileName: csvName(screen, todayIso()),
        })
      }
      className={`${BTN_SECONDARY} print:hidden`}
    >
      Baixar planilha
    </button>
  );
}
