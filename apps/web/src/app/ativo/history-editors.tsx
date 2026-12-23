"use client";

import Link from "next/link";

import { Pulse } from "@/components/card";
import { EventForm } from "@/components/corporate-events";
import { IncomeForm } from "@/components/income-form";
import { LoadError } from "@/components/load-error";
import { RecordDelete } from "@/components/record-delete";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { eventDeleteNote, eventDeleteQuestion } from "@/lib/event-delete";
import { incomeDeleteNote, incomeDeleteQuestion } from "@/lib/income-delete";

const NOT_FOUND =
  "Não achei este lançamento: ele pode ter sido excluído em outra aba. Feche esta janela e confira o histórico.";

/**
 * Janela de edição de um provento do histórico do ativo: o mesmo formulário de Proventos (valor,
 * tipo, datas, e a data com opcional), mais "Excluir provento". O provento vem da lista de
 * proventos, lida ao abrir. O estimado (B3 ou Yahoo) não se edita: só se exclui ou se lança o
 * valor recebido. `onChanged` roda depois de salvar ou excluir (quem usa fecha a janela).
 */
export function IncomeEditor({ id, onChanged }: { id: string; onChanged: () => Promise<void> }) {
  const income = useResource(api.getIncome);
  if (income.state.kind === "loading") {
    return <Pulse label="Carregando o provento…" className="bg-mist h-40 rounded-xl" />;
  }
  if (income.state.kind === "error") {
    return <LoadError message={income.state.message} onRetry={income.reload} />;
  }
  const event = income.state.data.events.find((item) => item.id === id);
  if (!event) return <p className="text-muted text-sm">{NOT_FOUND}</p>;
  return (
    <div className="flex flex-col gap-4">
      {event.source === "auto" ? (
        <p className="bg-mist text-muted rounded-lg px-3 py-2 text-sm">
          Este provento é uma estimativa (B3 ou Yahoo) e não se edita. Lance o valor recebido em{" "}
          <Link href="/proventos" className="text-brand font-semibold underline">
            Proventos
          </Link>{" "}
          para substituí-lo, ou exclua a estimativa abaixo.
        </p>
      ) : (
        <IncomeForm event={event} onSaved={onChanged} />
      )}
      <RecordDelete
        label="Excluir provento"
        question={incomeDeleteQuestion(event)}
        note={incomeDeleteNote(event)}
        remove={() => api.deleteIncome(event.id)}
        onDeleted={onChanged}
      />
    </div>
  );
}

/**
 * Janela de edição de um evento (desdobro, grupamento, bonificação, subscrição) do histórico do
 * ativo: o formulário de Lançamentos, mais "Excluir evento". Serve para corrigir a data, a
 * quantidade ou o custo, ou para tirar um evento que o extrato trouxe por engano.
 */
export function EventEditor({ id, onChanged }: { id: string; onChanged: () => Promise<void> }) {
  const events = useResource(api.listCorporateEvents);
  if (events.state.kind === "loading") {
    return <Pulse label="Carregando o evento…" className="bg-mist h-40 rounded-xl" />;
  }
  if (events.state.kind === "error") {
    return <LoadError message={events.state.message} onRetry={events.reload} />;
  }
  const event = events.state.data.find((item) => item.id === id);
  if (!event) return <p className="text-muted text-sm">{NOT_FOUND}</p>;
  return (
    <div className="flex flex-col gap-4">
      <EventForm event={event} onSaved={onChanged} />
      <RecordDelete
        label="Excluir evento"
        question={eventDeleteQuestion(event)}
        note={eventDeleteNote(event)}
        remove={() => api.deleteCorporateEvent(event.id)}
        onDeleted={onChanged}
      />
    </div>
  );
}
