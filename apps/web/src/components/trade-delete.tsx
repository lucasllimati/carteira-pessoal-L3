"use client";

import * as api from "@/lib/api";
import type { TradeItem } from "@/lib/api";
import { deleteNote, deleteQuestion } from "@/lib/trade-delete";

import { RecordDelete } from "./record-delete";

/**
 * Excluir uma compra ou venda salva, com confirmação. A do arquivo fica lembrada: importar o
 * mesmo arquivo de novo não a traz de volta. A API recusa se vendas posteriores dependem dela.
 * Quem usa fecha a janela em `onDeleted`; se a janela fechar no meio, nada quebra.
 */
export function TradeDelete({
  trade,
  onDeleted,
}: {
  trade: TradeItem;
  onDeleted: () => Promise<void> | void;
}) {
  return (
    <RecordDelete
      label="Excluir lançamento"
      question={deleteQuestion(trade)}
      note={deleteNote(trade)}
      remove={() => api.deleteTrade(trade.id)}
      onDeleted={onDeleted}
    />
  );
}
