"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useMemo, useState } from "react";

import { AssetName } from "@/components/asset-name";
import { StatRow, type Stat } from "@/components/charts/stat-row";
import { SignedMoney, SignedPercent } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { usePortfolio } from "@/components/portfolio-provider";
import { SaleSimulator } from "@/components/sale-simulator";
import { RevealGate } from "@/components/reveal-gate";
import { TradeForm } from "@/components/trade-form";
import { BTN_LINK, BTN_SECONDARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { type Resource, useResource } from "@/components/use-resource";
import { DollarGainCard } from "@/components/dollar-gain-card";
import { ReturnsCard } from "@/components/returns-card";
import { EvolutionCard } from "@/components/value-evolution-card";
import { Pulse } from "@/components/card";
import * as api from "@/lib/api";
import type { Position, Sale, TradeItem } from "@/lib/api";
import { neighbours, readAssetCode, soldSummary } from "@/lib/asset-page";
import { editKind, editNoun } from "@/lib/asset-history";
import { classNameOf } from "@/lib/class-key";
import { hasPublicHistory } from "@/lib/public-history";
import { count } from "@/lib/plural";
import {
  formatDate,
  formatMoney,
  formatPercent,
  formatPerUnit,
  formatQuantity,
} from "@/lib/format";

import { AssetHistoryTable } from "../carteira/asset-history-table";
import { ClassSelect } from "../carteira/balance-view";
import { RightsSection } from "../carteira/rights-section";
import { flaggedRows } from "@/lib/issues";
import { whenFree } from "@/lib/when-free";

import { AssetIncomeCard } from "./asset-income-card";
import { LinkedCodeNote } from "./linked-code-note";
import { PositionHistoryCard } from "./position-history-card";
import { CompanyReportCard } from "./company-report-card";
import { FundReportCard } from "./fund-report-card";
import { PublicHistoryCard } from "./public-history-card";
import { AssetIssues } from "./asset-issues";
import { AssetRankCard } from "./asset-rank-card";
import { AssetShortcuts } from "./asset-shortcuts";
import { AssetNotes } from "./asset-notes";
import { AssetDecisions } from "./asset-decisions";
import { AssetProfileForm } from "./asset-profile-form";
import { EventEditor, IncomeEditor } from "./history-editors";

/**
 * Tudo de um ativo numa tela (`/ativo?codigo=ITSA4`): posição e desempenho (aplicado ×
 * valor de mercado, proventos, retorno), o que conferir, a evolução no tempo, a quantidade
 * mês a mês, o cadastro (classe, setor, gestora, administrador, CNPJ) e o histórico completo,
 * com "Editar" em cada linha (compra, venda, provento, evento). Tudo vem das rotas que já
 * existem, filtradas pela sessão.
 * Também: rentabilidade do ativo contra os índices, proventos mês a mês por tipo, direitos
 * e recibos ligados a ele, anotações, o link para a ficha do IRPF e "anterior / próximo"
 * entre as posições abertas. Ativo já vendido mostra o resultado das vendas.
 */
export function AssetView() {
  const code = readAssetCode(useSearchParams().get("codigo"));
  if (!code) {
    return (
      <section className={`${CARD} min-w-0`}>
        <h1 className={CARD_TITLE}>Ativo não encontrado</h1>
        <p className={SUBTITLE}>
          Abra o ativo pelo código em{" "}
          <Link href="/carteira" className="text-brand font-semibold underline">
            Posições
          </Link>
          .
        </p>
      </section>
    );
  }
  return <AssetPage key={code} code={code} />;
}

function AssetPage({ code }: { code: string }) {
  const { data, hidden, quotes, refresh } = usePortfolio();
  const loadIssues = useCallback(() => whenFree(() => api.getPortfolioIssues(quotes)), [quotes]);
  const issues = useResource(loadIssues);
  const mine = useMemo(
    () =>
      issues.state.kind === "ready"
        ? issues.state.data.items.filter((i) => i.ticker === code || i.other === code)
        : [],
    [issues.state, code],
  );
  const comments = useMemo(() => flaggedRows(mine, hidden), [mine, hidden]);
  const [focus, setFocus] = useState<{ id: string; seq: number } | null>(null);
  // Sobe a cada edição do histórico: o card de quantidade e a tabela releem as linhas, juntos.
  const [version, setVersion] = useState(0);
  const [selling, setSelling] = useState(false);
  // Uma leitura só para o cadastro (corretora) e o histórico: a edição de uma linha nunca
  // abre com a corretora de antes da troca em lote.
  const trades = useResource(api.listTrades);
  const changed = async () => {
    setVersion((value) => value + 1);
    await Promise.all([refresh(), issues.reload(), trades.reload()]);
  };
  // `null` enquanto as compras carregam: o cartão só usa a data ao abrir o formulário.
  const lastBuy =
    trades.state.kind === "ready"
      ? (trades.state.data
          .filter((t) => t.ticker === code && t.side === "buy")
          .map((t) => t.trade_date)
          .sort()
          .at(-1) ?? null)
      : null;
  const position = data?.positions.find((p) => p.ticker === code) ?? null;
  // Sem posição nem venda, pode ter só provento ou evento: quem sabe é o histórico.
  const doubtful = data !== null && !position && !data.realized.some((s) => s.ticker === code);
  const known = useResource(
    useCallback(() => (doubtful ? hasHistory(code) : Promise.resolve(true)), [doubtful, code]),
  );
  const nav = data
    ? neighbours(
        data.positions.map((p) => p.ticker),
        code,
      )
    : null;
  const currency =
    position?.currency ?? data?.realized.find((s) => s.ticker === code)?.currency ?? "BRL";

  if (doubtful && known.state.kind === "loading") {
    return <Pulse label="Procurando o ativo…" className="bg-surface h-40 rounded-2xl" />;
  }
  if (doubtful && known.state.kind === "ready" && !known.state.data) {
    return <UnknownAsset code={code} currency={currency} quotes={quotes} />;
  }
  return (
    <div className="flex min-w-0 flex-col gap-6">
      <header className="flex flex-col gap-1">
        <nav aria-label="Navegar entre ativos" className="flex flex-wrap items-center gap-x-4">
          <Link href="/carteira" className={BTN_LINK}>
            Voltar para Posições
          </Link>
          {nav?.previous && (
            <Link
              href={`/ativo?codigo=${encodeURIComponent(nav.previous)}`}
              className={`${BTN_LINK} gap-1`}
            >
              <span aria-hidden="true">‹</span>
              <span className="sr-only">Ativo anterior: </span>
              {nav.previous}
            </Link>
          )}
          {nav?.next && (
            <Link
              href={`/ativo?codigo=${encodeURIComponent(nav.next)}`}
              className={`${BTN_LINK} gap-1`}
            >
              <span className="sr-only">Próximo ativo: </span>
              {nav.next}
              <span aria-hidden="true">›</span>
            </Link>
          )}
        </nav>
        <div
          className={`flex flex-wrap items-end gap-x-3 gap-y-1 ${data ? "" : "min-h-24 content-start sm:min-h-11 sm:content-end"}`}
        >
          <h1 className="font-display text-3xl font-semibold">{code}</h1>
          {position && <AssetName ticker={code} name={position.name} />}
          {position && (
            <span className="bg-mist rounded-full px-3 py-1 text-sm">{classNameOf(position)}</span>
          )}
          {position && (
            <button
              type="button"
              onClick={() => setSelling(true)}
              className={`${BTN_SECONDARY} sm:ml-auto`}
            >
              E se eu vender?
            </button>
          )}
          {position && (
            <Link
              href={`/analise/grafico?ativo=${encodeURIComponent(code)}`}
              className={BTN_SECONDARY}
            >
              Gráfico
            </Link>
          )}
          {position && (
            <Link
              href={`/analise/comparar?a=${encodeURIComponent(code)}`}
              className={BTN_SECONDARY}
            >
              Comparar
            </Link>
          )}
        </div>
      </header>

      <AssetShortcuts />

      {!position && <LinkedCodeNote ticker={code} />}

      {position ? (
        <PositionCard position={position} hidden={hidden} />
      ) : (
        <SoldCard
          sales={data ? data.realized.filter((sale) => sale.ticker === code) : null}
          hidden={hidden}
        />
      )}

      <AssetIssues
        ticker={code}
        items={mine}
        pricesChecked={issues.state.kind === "ready" && issues.state.data.prices_checked}
        hidden={hidden}
        onShow={(id) => setFocus((old) => ({ id, seq: (old?.seq ?? 0) + 1 }))}
        onFixed={changed}
      />

      <AssetRankCard code={code} />

      <EvolutionCard
        currency={currency}
        assetClass={null}
        hidden={hidden}
        quotes={quotes}
        ticker={code}
      />

      {position?.asset_class === "fiis" && (
        <FundReportCard ticker={code} price={position.market_price} quotes={quotes} />
      )}

      {position?.asset_class === "acoes" && (
        <CompanyReportCard ticker={code} price={position.market_price} />
      )}

      {position && <DollarGainCard positions={[position]} hidden={hidden} />}

      <PositionHistoryCard ticker={code} hidden={hidden} version={version} />

      <ReturnsCard currency={currency} ticker={code} assetClass={position} />

      <AssetIncomeCard ticker={code} hidden={hidden} />

      {/* Só com a carteira lida: antes disso a moeda do ativo ainda é um palpite. */}
      {data && hasPublicHistory(position?.asset_class ?? null) && (
        <PublicHistoryCard
          ticker={code}
          currency={currency}
          quotes={quotes}
          price={position?.market_price ?? null}
        />
      )}

      <RightsSection hidden={hidden} mainTicker={code} />

      <AssetDecisions ticker={code} lastBuy={lastBuy} />

      <AssetNotes ticker={code} />

      <section aria-labelledby="cadastro-ativo" className={`${CARD} min-w-0`}>
        <div>
          <h2 id="cadastro-ativo" className={CARD_TITLE}>
            Cadastro
          </h2>
          <p className={SUBTITLE}>
            Classe, categoria, setor, segmento, gestora, administrador e CNPJ (usados na
            distribuição e na ficha do IRPF) e a corretora das compras e vendas.{" "}
            <Link
              href={`/imposto?aba=irpf#ficha-${code}`}
              className="text-brand font-semibold underline"
            >
              Ver a ficha do IRPF
            </Link>
          </p>
        </div>
        {position && (
          <div className="flex flex-wrap items-center gap-2 text-sm font-medium">
            <span aria-hidden="true">Classe</span>
            <ClassSelect position={position} />
          </div>
        )}
        <AssetProfileForm
          ticker={code}
          trades={trades.state.kind === "ready" ? trades.state.data : null}
          onSaved={refresh}
          onBroker={changed}
        />
      </section>

      <HistoryCard
        code={code}
        hidden={hidden}
        comments={comments}
        focus={focus}
        version={version}
        trades={trades}
        onChanged={changed}
      />
      {position && data && (
        <Modal open={selling} onClose={() => setSelling(false)} title={`E se eu vender ${code}?`}>
          <SaleSimulator
            positions={[position]}
            summary={data.summary}
            currency={position.currency}
            hidden={hidden}
          />
        </Modal>
      )}
    </div>
  );
}

/** `false` quando a carteira nunca teve nada com este código (a API responde 404). */
async function hasHistory(code: string): Promise<boolean> {
  try {
    await api.getAssetHistory(code);
    return true;
  } catch (error) {
    if (error instanceof api.ApiError && error.status === 404) return false;
    throw error;
  }
}

/** Um código que nunca esteve na carteira: um cartão só, em vez de oito vazios. */
function UnknownAsset({
  code,
  currency,
  quotes,
}: {
  code: string;
  currency: Position["currency"];
  quotes: boolean;
}) {
  const list = useResource(useCallback(() => api.getWatchlist(false), []));
  const watched =
    list.state.kind === "ready" ? list.state.data.items.find((item) => item.ticker === code) : null;
  return (
    <div className="flex min-w-0 flex-col gap-6">
      <section className={`${CARD} min-w-0 items-start`}>
        <h1 className="font-display text-3xl font-semibold">{code}</h1>
        <p className="text-muted text-sm">
          {watched
            ? "Você acompanha este ativo sem ter comprado: ele não entra em nenhuma soma da carteira."
            : "Este ativo não está nesta carteira: não há compra, venda nem provento com esse código."}
        </p>
        <div className="flex flex-wrap gap-3">
          <Link href="/lancamentos" className={BTN_SECONDARY}>
            Lançar uma compra
          </Link>
          {watched ? (
            <Link href="/carteira" className={BTN_SECONDARY}>
              Ver em Posições
            </Link>
          ) : (
            <Link href="/analise/oportunidades" className={BTN_SECONDARY}>
              Acompanhar sem comprar
            </Link>
          )}
        </div>
      </section>
      {watched && (
        <section
          id="cadastro"
          aria-labelledby="cadastro-acompanhado"
          className={`${CARD} min-w-0 scroll-mt-24`}
        >
          <div>
            <h2 id="cadastro-acompanhado" className={CARD_TITLE}>
              Cadastro
            </h2>
            <p className={SUBTITLE}>
              O mesmo dos ativos da carteira. Quando você comprar, já está pronto.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-sm font-medium">
            <span aria-hidden="true">Classe</span>
            <ClassSelect position={watched} onChanged={list.reload} />
          </div>
          <AssetProfileForm
            ticker={code}
            trades={[]}
            onSaved={async () => undefined}
            onBroker={async () => undefined}
          />
        </section>
      )}
      <AssetRankCard code={code} />
      <PublicHistoryCard
        ticker={code}
        currency={watched?.currency ?? currency}
        quotes={quotes}
        price={null}
      />
    </div>
  );
}

function PositionCard({ position, hidden }: { position: Position; hidden: boolean }) {
  const currency = position.currency;
  const stats: Stat[] = [
    { label: "Quantidade", value: formatQuantity(position.quantity, hidden) },
    {
      label: "Preço médio",
      value: formatPerUnit(position.average_cost, currency, hidden),
      note: position.cost_pending
        ? "Incompleto: falta o custo de um evento ou a compra de uma venda"
        : undefined,
    },
    { label: "Valor aplicado (custo)", value: formatMoney(position.total_cost, currency, hidden) },
    {
      label: "Valor de mercado",
      value: position.market_value ? formatMoney(position.market_value, currency, hidden) : "—",
      note: position.market_value ? undefined : "Ligue as cotações para ver",
    },
    {
      label: "Ganho na cotação",
      value: position.unrealized_profit ? (
        <SignedMoney amount={position.unrealized_profit} currency={currency} hidden={hidden} />
      ) : (
        "—"
      ),
      note: position.unrealized_pct
        ? `${formatPercent(position.unrealized_pct, hidden)} sobre o aplicado`
        : undefined,
    },
    {
      label: "Proventos recebidos",
      value: formatMoney(position.income_received, currency, hidden),
    },
    {
      label: "Retorno total",
      value: position.total_return ? (
        <SignedMoney amount={position.total_return} currency={currency} hidden={hidden} />
      ) : (
        "—"
      ),
    },
    {
      label: "Retorno total (%)",
      value: position.total_return_pct ? (
        <SignedPercent value={position.total_return_pct} hidden={hidden} />
      ) : (
        "—"
      ),
    },
  ];
  return (
    <section aria-labelledby="posicao-ativo" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="posicao-ativo" className={CARD_TITLE}>
          Posição e desempenho
        </h2>
        <p className={SUBTITLE}>
          Retorno total = valor de mercado − valor aplicado + proventos recebidos.
        </p>
      </div>
      <StatRow stats={stats} />
    </section>
  );
}

function SoldCard({ sales, hidden }: { sales: Sale[] | null; hidden: boolean }) {
  if (sales === null) {
    return (
      <section key="carregando" className={`${CARD} min-h-[21rem] min-w-0 sm:min-h-60`}>
        <p className={SUBTITLE}>Carregando a posição…</p>
      </section>
    );
  }
  const summary = soldSummary(sales);
  return (
    <section aria-labelledby="vendido-ativo" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="vendido-ativo" className={CARD_TITLE}>
          Sem posição aberta
        </h2>
        <p className={SUBTITLE}>
          {summary
            ? "O resultado das vendas soma o lucro e o prejuízo de cada uma, pelo preço médio da época."
            : "Nenhuma venda registrada. O histórico abaixo mostra tudo o que já aconteceu com este código."}
        </p>
      </div>
      {summary && (
        <StatRow
          stats={[
            {
              label: "Resultado das vendas",
              value: (
                <SignedMoney amount={summary.profit} currency={summary.currency} hidden={hidden} />
              ),
              note: count(summary.count, "venda"),
            },
            {
              label: "Valor vendido",
              value: formatMoney(summary.proceeds, summary.currency, hidden),
            },
            { label: "Última venda", value: formatDate(summary.last) },
          ]}
        />
      )}
    </section>
  );
}

/** O que está aberto na janela de edição: a compra ou venda inteira, ou o id do provento ou evento. */
type Editing =
  | { kind: "trade"; trade: TradeItem; title: string }
  | { kind: "income" | "event"; id: string; title: string };

function HistoryCard({
  code,
  hidden,
  comments,
  focus,
  version,
  trades,
  onChanged,
}: {
  code: string;
  hidden: boolean;
  comments: ReadonlyMap<string, string>;
  focus: { id: string; seq: number } | null;
  /** Sobe a cada mudança no histórico (também a de fora, como "Lançar a compra que falta"). */
  version: number;
  /** Os lançamentos da carteira, lidos pela página. */
  trades: { state: Resource<TradeItem[]>; reload: () => Promise<void> };
  onChanged: () => Promise<void>;
}) {
  const [editing, setEditing] = useState<Editing | null>(null);

  // Depois de salvar ou excluir uma linha: fecha a janela e relê tudo (`onChanged` sobe a
  // `version`, que remonta a tabela).
  async function refreshAfterEdit() {
    setEditing(null);
    await onChanged();
  }

  return (
    <section aria-labelledby="historico-ativo" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="historico-ativo" className={CARD_TITLE}>
          Histórico completo
        </h2>
        <p className={SUBTITLE}>
          Compras, vendas, eventos e proventos em ordem, com a posição e o preço médio depois de
          cada passo. &quot;Editar&quot; abre a linha para mudar os dados (no provento, também a
          data com) ou excluir.
        </p>
      </div>
      {trades.state.kind === "error" && (
        <LoadError message={trades.state.message} onRetry={trades.reload} />
      )}
      <AssetHistoryTable
        key={version}
        ticker={code}
        comments={comments}
        focus={focus}
        hidden={hidden}
        onEdit={(row) => {
          const kind = editKind(row);
          if (kind === "trade") {
            if (trades.state.kind !== "ready") return;
            const trade = trades.state.data.find((item) => item.id === row.id);
            if (trade) setEditing({ kind, trade, title: `Editar ${editNoun(row)} de ${code}` });
            return;
          }
          setEditing({
            kind,
            id: row.id,
            title: `Editar ${editNoun(row)} de ${code}`,
          });
        }}
      />
      <Modal
        open={editing !== null}
        onClose={() => setEditing(null)}
        title={editing?.title ?? ""}
        wide={editing?.kind === "trade"}
      >
        {editing && (
          <RevealGate hidden={hidden}>
            {editing.kind === "trade" ? (
              <TradeForm
                trade={editing.trade}
                trades={trades.state.kind === "ready" ? trades.state.data : undefined}
                onSaved={refreshAfterEdit}
                onDeleted={refreshAfterEdit}
              />
            ) : editing.kind === "income" ? (
              <IncomeEditor key={editing.id} id={editing.id} onChanged={refreshAfterEdit} />
            ) : (
              <EventEditor key={editing.id} id={editing.id} onChanged={refreshAfterEdit} />
            )}
          </RevealGate>
        )}
      </Modal>
    </section>
  );
}
