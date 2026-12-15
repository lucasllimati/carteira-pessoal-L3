"use client";

import { useState } from "react";

import * as api from "@/lib/api";
import { saveFile } from "@/lib/save-file";

import { usePortfolio } from "./portfolio-provider";
import { BTN_SECONDARY } from "./ui";

/** Baixar a carteira em uso para editar fora e enviar de volta. O CSV não leva proventos. */
export function SheetDownload({ excelOnly = false }: { excelOnly?: boolean }) {
  const { offline } = usePortfolio();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function download(format: api.SheetFormat) {
    setBusy(true);
    setError(null);
    try {
      saveFile(await api.downloadTradeSheet(format));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Não foi possível baixar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={busy || offline}
          onClick={() => void download("xlsx")}
          className={BTN_SECONDARY}
        >
          Baixar em Excel
        </button>
        {!excelOnly && (
          <button
            type="button"
            disabled={busy || offline}
            onClick={() => void download("csv")}
            className={BTN_SECONDARY}
          >
            Baixar em CSV
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
    </div>
  );
}
