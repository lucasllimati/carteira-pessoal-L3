"use client";

import { useState } from "react";

import { QuotesInvite } from "@/components/quotes-invite";
import { Card, CardHeader } from "@/components/card";
import { LoadError } from "@/components/load-error";
import { SignedMoney } from "@/components/finance";
import { usePortfolio } from "@/components/portfolio-provider";
import { TermHint } from "@/components/term-hint";
import { BTN_SECONDARY } from "@/components/ui";
import type { Resource } from "@/components/use-resource";
import type { PortfolioReturns } from "@/lib/api";
import { todayIso } from "@/lib/forms";
import { formatDate, formatMoney, formatPercent, isNegative } from "@/lib/format";
import { gainSummary, type GainLine } from "@/lib/returns";

/**
 * "Quanto a bolsa rendeu": uma linha para o mês, outra para o ano e outra desde o início, com
 * as duas rentabilidades (em reais e em %), o CDI e os proventos ao lado (a mesma conta da Rentabilidade: aporte não é ganho). Sem cotações, só o
 * convite para ligá-las (a conta precisa delas). A rentabilidade vem da Visão geral, que a
 * busca uma vez para este cartão e para a frase-resumo do topo.
 */
export function ReturnsSnapshot({
  returns,
  reload,
}: {
  returns: Resource<PortfolioReturns | null>;
  reload: () => Promise<void>;
}) {
  const { quotes, refresh, status, hidden } = usePortfolio();
  const [refreshing, setRefreshing] = useState(false);
  const busy = refreshing || status.kind === "loading";

  return (
    <Card labelledBy="quanto-rendeu">
      <CardHeader
        id="quanto-rendeu"
        title="Quanto a bolsa rendeu"
        subtitle={
          <>
            Ganho em reais (valorização, vendas e proventos), sem contar o que você aportou, ao lado
            do CDI <TermHint term="CDI" />
          </>
        }
        action={{ label: "Ver rentabilidade", href: "/analise#rentabilidade" }}
      />
      {quotes ? (
        <>
          <Gains state={returns} hidden={hidden} reload={reload} />
          <div>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setRefreshing(true);
                void Promise.all([refresh(), reload()]).finally(() => setRefreshing(false));
              }}
              className={BTN_SECONDARY}
            >
              {busy ? "Atualizando…" : "Atualizar cotações"}
            </button>
          </div>
        </>
      ) : (
        <QuotesInvite reason="Ligue as cotações para ver quanto a bolsa rendeu no mês, no ano e desde o início, ao lado do CDI." />
      )}
    </Card>
  );
}

export function Gains({
  state,
  hidden,
  reload,
}: {
  state: Resource<PortfolioReturns | null>;
  hidden: boolean;
  reload: () => Promise<void>;
}) {
  if (state.kind === "loading") {
    return (
      <p role="status" className="text-muted text-sm">
        Calculando quanto rendeu…
      </p>
    );
  }
  // Erro não é "sem dados": diz o que houve e deixa tentar de novo.
  if (state.kind === "error") {
    return (
      <LoadError
        message={`Não deu para calcular agora. ${state.message}`}
        onRetry={reload}
        className="bg-mist"
      />
    );
  }
  const partial = state.data?.fx_missing === true;
  const summary = state.data ? gainSummary(state.data, todayIso()) : null;
  if (!summary) {
    return (
      <p className="text-muted text-sm">
        {partial
          ? "Faltou a cotação do dólar no Banco Central, e a carteira não tem ativos em reais para mostrar à parte. Tente de novo em alguns minutos."
          : "Sem histórico de preços dos seus ativos ainda. Confira se as compras foram importadas."}
      </p>
    );
  }
  return (
    <>
      {partial && (
        <p role="status" className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
          Só a parte em reais: faltou a cotação do dólar no Banco Central. Tente de novo em alguns
          minutos para ver a carteira inteira.
        </p>
      )}
      <div className="@container">
        <table className="w-full text-sm">
          <thead>
            <tr>
              <th scope="col" className={th}>
                Período
              </th>
              <th scope="col" className={th}>
                Em reais
              </th>
              <th scope="col" className={th}>
                Em %
              </th>
              <th scope="col" className={`${th} hidden @md:table-cell`}>
                CDI
              </th>
              <th scope="col" className={`${th} hidden @md:table-cell`}>
                Proventos
              </th>
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            <Line label="Este mês" line={summary.month} hidden={hidden} />
            <Line label="Este ano" line={summary.year} hidden={hidden} />
            <Line
              label="Desde o início"
              since={summary.total?.since}
              line={summary.total}
              hidden={hidden}
            />
          </tbody>
        </table>
      </div>
      <WhyItDiffers />
    </>
  );
}

/** As diferenças entre este ganho e o do topo são as do teste `test_gains_reconcile.py`. */
export function WhyItDiffers() {
  return (
    <details className="text-sm">
      <summary className="text-brand cursor-pointer font-medium">
        Por que difere do resultado lá em cima
      </summary>
      <ul className="text-muted mt-2 flex list-disc flex-col gap-1 pl-5">
        <li>
          O resultado do topo olha só o que você ainda tem, contra o que pagou. Aqui entram também o
          lucro ou o prejuízo do que você já vendeu e os proventos desses ativos.
        </li>
        <li>
          Aqui a conta começa no fechamento do primeiro dia: o que subiu ou caiu entre a sua
          primeira compra e aquele fechamento fica de fora.
        </li>
        <li>
          Bonificação com custo declarado aumenta o custo no topo, mas não conta como dinheiro que
          saiu do seu bolso aqui.
        </li>
        <li>
          Com ativos em dólar, aqui tudo vira reais pelo dólar de cada dia; o topo mostra uma moeda
          por vez.
        </li>
      </ul>
    </details>
  );
}

const th = "text-muted px-2 pb-2 text-right font-medium first:pl-0 first:text-left last:pr-0";
const td = "px-2 py-3 text-right tabular-nums first:pl-0 first:text-left last:pr-0";

function Line({
  label,
  since,
  line,
  hidden,
}: {
  label: string;
  since?: string;
  line: GainLine | null;
  hidden: boolean;
}) {
  const name = (
    <th scope="row" className={`${td} font-medium`}>
      {label}
      {since && <span className="text-muted block text-xs font-normal">{formatDate(since)}</span>}
    </th>
  );
  if (line === null) {
    return (
      <tr>
        {name}
        <td colSpan={4} className={`${td} text-muted`}>
          sem dado ainda
        </td>
      </tr>
    );
  }
  const income =
    isNegative(line.income) || line.income === "0.00"
      ? null
      : formatMoney(line.income, "BRL", hidden);
  return (
    <tr>
      {name}
      <td className={td}>
        <SignedMoney
          amount={line.gain}
          currency="BRL"
          hidden={hidden}
          className="font-semibold"
          gainLabel="ganho"
          lossLabel="perda"
        />
        {/* Em cartão estreito os proventos (e o CDI) descem de coluna, em vez de rolar de lado. */}
        {income && (
          <span className="text-muted block text-xs @md:hidden">{income} em proventos</span>
        )}
      </td>
      <td className={`${td} font-semibold`}>
        {line.pct === null ? "—" : formatPercent(line.pct, hidden)}
        {line.cdi !== null && (
          <span className="text-muted block text-xs font-normal @md:hidden">
            CDI {formatPercent(line.cdi, hidden)}
          </span>
        )}
      </td>
      <td className={`${td} text-muted hidden @md:table-cell`}>
        {line.cdi === null ? "—" : formatPercent(line.cdi, hidden)}
      </td>
      <td className={`${td} text-muted hidden @md:table-cell`}>{income ?? "—"}</td>
    </tr>
  );
}
