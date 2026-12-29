"use client";

import Link from "next/link";
import { useState } from "react";

import { Pulse } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { PortfolioUnavailable } from "@/components/service-status";
import { BTN_LINK, BTN_PRIMARY, CARD, CARD_TITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import {
  accountPlaces,
  holdingPlaces,
  loanRows,
  positionPlaces,
  type SheetPlace,
  type SheetRow,
} from "@/lib/family-sheet";
import { formatDate } from "@/lib/format";
import { todayIso } from "@/lib/forms";

const load = () => Promise.all([api.listFinanceAccounts(), api.listHoldings(), api.listLoans()]);
/** Para completar à mão no papel: o app não guarda contatos nem senhas. */
const BY_HAND = [
  "Contador ou quem faz o imposto",
  "Gerente ou contato da corretora",
  "Seguro de vida (empresa e número)",
  "Onde estão os documentos",
  "Testamento ou inventário (onde está e quem cuida)",
  "Quem avisar primeiro (nome e telefone)",
  "Previdência e FGTS (quem recebe)",
  "Conferido em (rever uma vez por ano)",
];

/**
 * "Folha para a família": onde está cada conta e investimento, para imprimir e guardar. Não
 * tem senha, e os valores só entram se a pessoa marcar.
 */
export function FamilySheet() {
  const { data, hidden, offline, activePortfolio, portfolios } = usePortfolio();
  const { state, reload } = useResource(load);
  const [values, setValues] = useState(false);
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  if (!data && offline) return <PortfolioUnavailable />;
  if (state.kind === "loading" || !data) {
    return <Pulse label="Montando a folha…" className="bg-surface h-96 rounded-2xl" />;
  }
  const [accounts, holdings, loans] = state.data;
  const debts = loanRows(loans, hidden);
  const several = portfolios.length > 1 && activePortfolio;
  return (
    <div className="flex max-w-3xl flex-col gap-6 print:gap-0">
      <div className="flex flex-col gap-3">
        <h1 className="sr-only print:not-sr-only print:text-xl print:font-semibold">
          Onde está cada conta e investimento
        </h1>
        <div className="flex flex-col gap-3 print:hidden">
          <Link href="/familia" className={`${BTN_LINK} self-start`}>
            Voltar para Família
          </Link>
          <p className="text-muted text-sm">
            Imprima e guarde num lugar seguro, para alguém de confiança achar tudo se você não puder
            ajudar. A folha não tem senhas: não escreva nenhuma nela.
          </p>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
            <button type="button" onClick={() => window.print()} className={BTN_PRIMARY}>
              Imprimir ou salvar em PDF
            </button>
            <label className="flex min-h-11 items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={values}
                onChange={(event) => setValues(event.target.checked)}
                className="size-4 accent-[var(--brand)]"
              />
              Mostrar valores
            </label>
          </div>
        </div>
        <p className="text-muted text-sm">
          Feita em {formatDate(todayIso())}.
          {several && ` Investimentos da carteira "${activePortfolio.name}".`}
        </p>
      </div>
      <Places
        id="folha-contas"
        title="Contas e cartões"
        places={accountPlaces(accounts, hidden)}
        values={values}
        empty="Nenhuma conta cadastrada em Finanças."
      />
      <Places
        id="folha-bolsa"
        title="Ações, fundos e exterior"
        places={positionPlaces(data.positions, hidden)}
        values={values}
        empty="Nenhum ativo na carteira."
      />
      <Places
        id="folha-renda-fixa"
        title="Renda fixa e outros"
        places={holdingPlaces(holdings, hidden)}
        values={values}
        empty="Nenhum investimento cadastrado."
      />
      {debts.length > 0 && (
        <section aria-labelledby="folha-dividas" className={CARD}>
          <h2 id="folha-dividas" className={CARD_TITLE}>
            Dívidas
          </h2>
          <Rows rows={debts} values={values} />
        </section>
      )}
      <section aria-labelledby="folha-mao" className={CARD}>
        <h2 id="folha-mao" className={CARD_TITLE}>
          Para completar à mão
        </h2>
        <ul className="flex flex-col gap-5 text-sm">
          {BY_HAND.map((label) => (
            <li key={label} className="border-line border-b pb-6">
              {label}:
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

export function Places({
  id,
  title,
  places,
  values,
  empty,
}: {
  id: string;
  title: string;
  places: SheetPlace[];
  values: boolean;
  empty: string;
}) {
  return (
    <section aria-labelledby={id} className={CARD}>
      <h2 id={id} className={CARD_TITLE}>
        {title}
      </h2>
      {places.length === 0 && <p className="text-muted text-sm">{empty}</p>}
      {places.map(({ place, rows }) => (
        <div key={place} className="break-inside-avoid">
          <h3 className="font-semibold">{place}</h3>
          <Rows rows={rows} values={values} />
        </div>
      ))}
    </section>
  );
}

function Rows({ rows, values }: { rows: SheetRow[]; values: boolean }) {
  return (
    <ul className="divide-line divide-y text-sm">
      {rows.map((row, index) => (
        <li key={`${row.name}-${index}`} className="flex justify-between gap-4 py-2">
          <span className="min-w-0">
            <span className="font-medium break-words">{row.name}</span>
            <span className="text-muted block">{row.detail}</span>
          </span>
          {values && <span className="shrink-0 tabular-nums">{row.value}</span>}
        </li>
      ))}
    </ul>
  );
}
