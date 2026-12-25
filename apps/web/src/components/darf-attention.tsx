"use client";

import { TermHint } from "@/components/term-hint";
import Link from "next/link";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

import * as api from "@/lib/api";
import { whenFree } from "@/lib/when-free";
import { formatDate, formatMoney, formatMonthLong } from "@/lib/format";
import { darfsByStatus, thermometer, type Thermometer } from "@/lib/tax";

import { usePortfolio } from "./portfolio-provider";

type Attention = {
  upcoming: api.TaxMonth[];
  past: api.TaxMonth[];
  /** Vendas de ações deste mês contra o limite de isenção. */
  exemption: Thermometer;
};

/** Sicalc Web, onde a Receita emite o DARF (página oficial; o app não envia nada para lá). */
export const SICALC_URL = "https://sicalc.receita.fazenda.gov.br/sicalc/principal";

/** Link para o Sicalc, aberto em outra aba. */
export function SicalcLink() {
  return (
    <a
      href={SICALC_URL}
      target="_blank"
      rel="noopener noreferrer"
      className="font-medium underline underline-offset-4"
    >
      Sicalc da Receita
    </a>
  );
}

const AttentionContext = createContext<Attention | null>(null);

/**
 * DARFs que pedem atenção (a pagar ou vencidos sem pagamento), calculados uma vez para a
 * moldura inteira: o selo do menu e o cartão da Visão geral leem daqui.
 *
 * O cálculo refaz o ledger (pesado e limitado a um por pessoa no servidor), então só roda
 * ao abrir o app e depois de mudanças que mexem no imposto: DARF marcado como pago
 * (`TAX_CHANGED_EVENT`) e lançamentos, importações ou desfazer (`LEDGER_CHANGED_EVENT`).
 * Trocar de carteira ou ligar as cotações não refaz (o imposto é sempre da principal).
 * Se um cálculo falhar (servidor ocupado), fica o último resultado.
 */
export function DarfAttentionProvider({ children }: { children: React.ReactNode }) {
  const [attention, setAttention] = useState<Attention | null>(null);
  const latest = useRef(0);

  const load = useCallback(async () => {
    const request = ++latest.current;
    try {
      const tax = await whenFree(api.getMonthlyTax);
      if (request !== latest.current) return;
      setAttention({
        ...darfsByStatus(tax.months, tax.today),
        exemption: thermometer(tax.months, tax.today.slice(0, 7), tax.stock_exemption_limit_now),
      });
    } catch {
      // Servidor ocupado ou fora do ar: mantém o último aviso (sem laço de novas tentativas).
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- busca ao montar; o estado só muda depois da resposta da API
    void load();
    const onChange = () => void load();
    window.addEventListener(api.TAX_CHANGED_EVENT, onChange);
    window.addEventListener(api.LEDGER_CHANGED_EVENT, onChange);
    return () => {
      window.removeEventListener(api.TAX_CHANGED_EVENT, onChange);
      window.removeEventListener(api.LEDGER_CHANGED_EVENT, onChange);
    };
  }, [load]);

  return <AttentionContext.Provider value={attention}>{children}</AttentionContext.Provider>;
}

function useAttention(): Attention | null {
  return useContext(AttentionContext);
}

/** Os DARFs que pedem atenção, já calculados pela moldura (a Agenda lê daqui). */
export const useDarfAttention = useAttention;

/** Quanto das vendas de ações do mês ainda cabe na isenção (só da carteira principal). */
export function useStockExemption(): Thermometer | null {
  return useAttention()?.exemption ?? null;
}

/** Quantos DARFs pedem atenção e se algum já venceu (0 = nada a mostrar). */
export function useDarfAttentionCount(): { count: number; overdue: boolean } {
  const attention = useAttention();
  if (!attention) return { count: 0, overdue: false };
  return {
    count: attention.upcoming.length + attention.past.length,
    overdue: attention.past.length > 0,
  };
}

/** Selo do item "Imposto de renda" no menu: quantos DARFs pedem atenção (sem nenhum,
 * mostra o `fallback`, como o ponto de página atual). Vencido leva "!" além da cor. */
export function DarfMenuBadge({ fallback = null }: { fallback?: React.ReactNode }) {
  const { count, overdue } = useDarfAttentionCount();
  if (count === 0) return fallback;
  return (
    <span
      className={`grid min-w-[1.125rem] place-items-center rounded-full px-1 text-xs font-semibold ${
        overdue ? "bg-loss/15 text-loss" : "bg-accent text-on-accent"
      }`}
    >
      <span aria-hidden="true">
        {count}
        {overdue ? "!" : ""}
      </span>
      <span className="sr-only">
        {count === 1 ? "1 DARF pede atenção" : `${count} DARFs pedem atenção`}
        {overdue ? " (há vencido sem pagamento)" : ""}
      </span>
    </span>
  );
}

/** Cartão da Visão geral: o próximo DARF a pagar e os vencidos sem pagamento. */
export function DarfAlertCard() {
  const attention = useAttention();
  const { hidden } = usePortfolio();
  if (!attention || (attention.upcoming.length === 0 && attention.past.length === 0)) return null;
  const next = attention.upcoming[0];
  const overdue = attention.past;
  const shown = [...overdue, ...(next ? [next] : [])];
  const estimated = shown.some((m) => m.estimated);
  const uncertain = shown.some((m) => m.uncertain);
  return (
    <section
      aria-labelledby="darf-alerta"
      className={`flex flex-col gap-2 rounded-2xl p-5 text-sm sm:flex-row sm:items-center sm:justify-between ${
        overdue.length > 0 ? "bg-loss/10" : "bg-warn-bg text-warn-ink"
      }`}
    >
      <div className="flex flex-col gap-1">
        <h2 id="darf-alerta" className="flex items-center gap-1 font-semibold">
          {overdue.length > 0
            ? overdue.length === 1
              ? `DARF de ${formatMonthLong(overdue[0].month)} venceu sem pagamento`
              : `${overdue.length} DARFs venceram sem pagamento`
            : "DARF a pagar"}
          <TermHint term="DARF" />
        </h2>
        <p>
          É a guia do imposto sobre o lucro das vendas. O app calcula o valor pelos seus
          lançamentos; você paga no app do banco.
        </p>
        {next && (
          <p>
            {formatMoney(next.darf, "BRL", hidden)} de {formatMonthLong(next.month)}, vence em{" "}
            {formatDate(next.due_date as string)}.
          </p>
        )}
        {overdue.length > 0 && (
          <p>
            Se já pagou, marque como pago; se não, emita a guia no <SicalcLink />, que já soma multa
            e juros.
          </p>
        )}
        {uncertain && (
          <p>
            <strong>O valor pode mudar:</strong> falta o custo de alguma venda. Veja qual e corrija
            antes de pagar.
          </p>
        )}
        {estimated && (
          <p>
            Há venda lançada pelo extrato, que traz a data de liquidação (alguns dias depois do
            pregão): perto da virada do mês, o vencimento certo pode ser antes do mostrado. Confira
            a data no Sicalc antes de pagar.
          </p>
        )}
      </div>
      <Link
        href="/imposto"
        className="bg-surface hover:bg-mist focus-visible:outline-brand self-start rounded-full px-4 py-2 font-semibold focus-visible:outline-2 sm:self-center"
      >
        Ver o imposto
      </Link>
    </section>
  );
}
