"use client";

import { useCallback } from "react";

import { Pulse } from "@/components/card";
import { StatRow, type Stat } from "@/components/charts/stat-row";
import { LoadError } from "@/components/load-error";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatPerUnit, formatShare } from "@/lib/format";
import { formatPriceToBook, priceToBook, priceToBookNote, reportMonth } from "@/lib/fund-report";
import { count } from "@/lib/plural";

/**
 * O que o fundo imobiliário declarou à CVM: valor patrimonial da cota, P/VP com o preço de
 * hoje, vacância e cotistas. Dado público: não usa a quantidade da pessoa.
 */
export function FundReportCard({ ticker, price }: { ticker: string; price: string | null }) {
  const load = useCallback(() => api.getFundReports([ticker]), [ticker]);
  const { state, reload } = useResource(load);
  return (
    <section aria-labelledby="dados-do-fundo" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="dados-do-fundo" className={CARD_TITLE}>
          Dados do fundo
        </h2>
        <p className={SUBTITLE}>
          Do informe que o próprio fundo entrega à CVM. Não é recomendação de compra ou venda.
        </p>
      </div>
      {state.kind === "loading" ? (
        <Pulse label="Lendo os informes da CVM…" className="bg-mist h-20 rounded-xl" />
      ) : state.kind === "error" ? (
        <LoadError message={state.message} onRetry={reload} />
      ) : (
        <FundReportBody ticker={ticker} report={state.data.items[0] ?? null} price={price} />
      )}
    </section>
  );
}

export function FundReportBody({
  ticker,
  report,
  price,
}: {
  ticker: string;
  report: api.FundReport | null;
  price: string | null;
}) {
  if (report === null) {
    return (
      <p className="text-sm">
        A CVM não tem o informe de {ticker} como fundo imobiliário. Fiagros e recibos de subscrição
        não aparecem nele.
      </p>
    );
  }
  const pvp = priceToBook(price, report.book_value);
  const { vacancy } = report;
  const stats: Stat[] = [
    {
      label: "P/VP",
      value: pvp === null ? "—" : formatPriceToBook(pvp),
      note:
        pvp !== null
          ? priceToBookNote(pvp)
          : price === null
            ? "Ligue as cotações para ver"
            : "O preço e o informe não parecem da mesma cota (houve desdobramento?)",
    },
    {
      label: "Valor patrimonial por cota",
      value: formatPerUnit(report.book_value, "BRL", false),
      note: `Informe de ${reportMonth(report.reference)}`,
    },
    {
      label: "Vacância",
      value: vacancy === null || vacancy.doubtful ? "—" : formatShare(vacancy.percent),
      note:
        vacancy === null
          ? "Sem imóvel pronto para renda no informe, ou sem o dado"
          : vacancy.doubtful
            ? `O fundo declarou ${formatShare(vacancy.percent)}, que pode ser a ocupação. Confira no relatório dele`
            : `Área vaga em ${count(vacancy.buildings, "imóvel", "imóveis")}, ${reportMonth(vacancy.reference)}`,
    },
    {
      label: "Cotistas",
      value: report.holders === null ? "—" : new Intl.NumberFormat("pt-BR").format(report.holders),
    },
  ];
  return <StatRow stats={stats} />;
}
