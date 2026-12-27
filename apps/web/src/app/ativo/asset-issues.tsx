"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Modal } from "@/components/modal";
import { RevealGate } from "@/components/reveal-gate";
import { TradeForm } from "@/components/trade-form";
import {
  confirmIssue,
  dropLoan,
  setIncomeExDate,
  type PortfolioIssue,
  type TradeSide,
} from "@/lib/api";
import type { BuyPrefill } from "@/lib/buy-link";
import { formatDate, formatMonth, formatQuantity } from "@/lib/format";
import {
  describeIssue,
  groupByAsset,
  isRightsCode,
  issueKey,
  kindSummary,
  mismatchHint,
  mismatchRuns,
  missingTrade,
  saleShortage,
} from "@/lib/issues";

import { TickerChange } from "../carteira/issues-card";
import { IncomeEditor } from "./history-editors";

const LINK =
  "text-brand focus-visible:outline-brand inline-flex min-h-11 items-center rounded-sm text-sm font-semibold whitespace-nowrap hover:underline focus-visible:outline-2";
const ITEM = "bg-surface text-ink flex flex-col gap-1 rounded-xl px-4 py-3";
/** O lançamento que falta, para abrir o formulário já com a operação certa. */
type Missing = Pick<BuyPrefill, "quantity" | "currency"> & { side: TradeSide };

/**
 * O que conferir num ativo (`#conferir` na tela do ativo): os avisos da central agrupados
 * por tipo e explicados uma vez só. Os proventos que não batem viram trechos com a mesma
 * diferença ("de jan/24 a mar/24, 3 pagamentos: a carteira tinha 10 a mais"), que apontam
 * para o lançamento que falta. "Ver no histórico" destaca a linha na tabela abaixo.
 *
 * Cada trecho deixa informar a data com (a posição conferida passa a ser a daquele dia) e
 * editar o pagamento, ou os pagamentos um por um, numa janela, sem sair da tela.
 */
export function AssetIssues({
  ticker,
  items,
  pricesChecked,
  hidden,
  onShow,
  onFixed,
}: {
  ticker: string;
  items: PortfolioIssue[];
  pricesChecked: boolean;
  hidden: boolean;
  onShow: (id: string) => void;
  onFixed: () => Promise<void>;
}) {
  const [joining, setJoining] = useState<PortfolioIssue | null>(null);
  // Lançar a compra ou venda que falta, já com o ativo, a operação e a diferença.
  const [adding, setAdding] = useState<Missing | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // O pagamento aberto para editar (o mesmo formulário de Proventos, com a data com).
  const [editingIncome, setEditingIncome] = useState<string | null>(null);
  // Direito ou recibo: a quantidade vem do extrato, então lançar compra não resolve (ADR 0030).
  const rights = isRightsCode(ticker);
  // "Está certo assim": guarda a confirmação de cada aviso e recarrega a tela.
  const confirm = async (issues: PortfolioIssue[]) => {
    setConfirming(true);
    setError(null);
    try {
      for (const issue of issues) await confirmIssue(issue);
      await onFixed();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Não foi possível confirmar.");
    } finally {
      setConfirming(false);
    }
  };
  // "É empréstimo": a venda e a compra saem juntas (dá para trazer de volta pela Lixeira).
  const loan = async (issue: PortfolioIssue) => {
    const back = issue.kind === "loan_return" ? issue.trade_id : issue.other_id;
    if (!issue.trade_id || !back) return;
    setConfirming(true);
    setError(null);
    try {
      await dropLoan(issue.kind === "loan_return" ? null : issue.trade_id, back);
      await onFixed();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Não foi possível tirar os dois.");
    } finally {
      setConfirming(false);
    }
  };
  const any = items.length > 0;
  // Vindo da central (`#conferir`), rola até aqui quando os avisos chegam.
  useEffect(() => {
    if (any && window.location.hash === "#conferir") {
      document.getElementById("conferir")?.scrollIntoView({ block: "start" });
    }
  }, [any]);
  if (!any) return null;
  // A troca de código aparece pelo código novo: conta tudo como deste ativo.
  const kinds = groupByAsset(items.map((issue) => ({ ...issue, ticker })))[0].kinds;
  const summary = kinds.map((k) => kindSummary(k.kind, k.count)).join(", ");
  const runs = mismatchRuns(items);
  const others = items.filter(
    (issue) => issue.kind !== "income_quantity_mismatch" && issue.kind !== "ticker_change",
  );
  const changes = items.filter((issue) => issue.kind === "ticker_change");
  const target = (issue: PortfolioIssue) => issue.trade_id ?? issue.income_id;

  return (
    <section
      id="conferir"
      aria-labelledby="conferir-titulo"
      className="bg-warn-bg text-warn-ink flex scroll-mt-24 flex-col gap-3 rounded-2xl p-4 sm:p-5"
    >
      <div className="flex flex-col gap-1">
        <h2 id="conferir-titulo" className="font-display text-lg font-semibold">
          O que conferir
        </h2>
        <p className="text-sm">
          {summary.charAt(0).toUpperCase() + summary.slice(1)}. As linhas do histórico vêm
          destacadas com o comentário de cada aviso.
          {!pricesChecked && " Ligue as cotações para conferir também os preços."}
        </p>
      </div>
      <ul className="flex flex-col gap-2">
        {changes.map((issue) => (
          <li key={issueKey(issue)} className={ITEM}>
            <p className="font-semibold">{describeIssue(issue, hidden).title}</p>
            <p className="text-muted text-sm">{describeIssue(issue, hidden).detail}</p>
            <button
              type="button"
              onClick={() => setJoining(issue)}
              className={`${LINK} self-start`}
            >
              Juntar histórico
            </button>
          </li>
        ))}
        {others.map((issue) => {
          const text = describeIssue(issue, hidden);
          const id = target(issue);
          return (
            <li key={issueKey(issue)} className={ITEM}>
              <p className="font-semibold">{text.title}</p>
              <p className="text-muted text-sm">{text.detail}</p>
              <div className="flex flex-wrap gap-x-4">
                {issue.kind === "round_trip" && (
                  <button
                    type="button"
                    disabled={confirming}
                    onClick={() => void loan(issue)}
                    className={LINK}
                  >
                    É empréstimo: tirar os dois
                  </button>
                )}
                {issue.kind === "loan_return" && (
                  <button
                    type="button"
                    disabled={confirming}
                    onClick={() => void loan(issue)}
                    className={LINK}
                  >
                    É a volta: tirar a compra
                  </button>
                )}
                {issue.kind === "cost_pending" && (
                  <Link href="/lancamentos#eventos" className={LINK}>
                    Informar custo
                  </Link>
                )}
                {issue.kind === "sale_shortfall" && (
                  <button
                    type="button"
                    onClick={() =>
                      setAdding({
                        side: "buy",
                        quantity: saleShortage(issue),
                        currency: issue.currency,
                      })
                    }
                    className={LINK}
                  >
                    Lançar a compra que falta
                  </button>
                )}
                {issue.kind === "sale_shortfall" && <SearchEvents />}
                {id && (
                  <button type="button" onClick={() => onShow(id)} className={LINK}>
                    Ver no histórico
                  </button>
                )}
                {issue.fingerprint && (
                  <button
                    type="button"
                    disabled={confirming}
                    onClick={() => confirm([issue])}
                    aria-label={
                      issue.kind === "round_trip"
                        ? `Foi venda e compra mesmo: ${formatDate(issue.trade_date ?? "")}`
                        : issue.kind === "loan_return"
                          ? `Foi compra mesmo: ${formatDate(issue.trade_date ?? "")}`
                          : `Está certo: ${text.title}`
                    }
                    className={LINK}
                  >
                    {issue.kind === "round_trip"
                      ? "Foi venda e compra mesmo"
                      : issue.kind === "loan_return"
                        ? "Foi compra mesmo"
                        : "Está certo"}
                  </button>
                )}
              </div>
            </li>
          );
        })}
        {runs.length > 0 && (
          <li className={ITEM}>
            <p className="font-semibold">Proventos do extrato que não batem com a carteira</p>
            <p className="text-muted text-sm">
              O extrato da B3 pagou por uma quantidade diferente da que a carteira tinha na data
              com. Pagamentos seguidos com a mesma diferença costumam vir de um único lançamento
              faltando ou a mais, antes do primeiro deles.
            </p>
            <ol className="mt-1 flex flex-col gap-2">
              {runs.map((run) => {
                const first = run.issues[0];
                const period =
                  run.first.slice(0, 7) === run.last.slice(0, 7)
                    ? formatDate(run.first)
                    : `de ${formatMonth(run.first.slice(0, 7))} a ${formatMonth(run.last.slice(0, 7))}`;
                return (
                  <li
                    key={`${run.first}-${run.difference}`}
                    className="border-line border-l-2 pl-3"
                  >
                    <p className="text-sm font-semibold">
                      {period} · {run.count === 1 ? "1 pagamento" : `${run.count} pagamentos`}:
                      extrato {formatQuantity(first.quantity ?? "0", hidden)}, carteira{" "}
                      {formatQuantity(first.held ?? "0", hidden)}
                    </p>
                    <p className="text-muted text-sm">
                      {mismatchHint(run.difference, hidden, rights)}
                    </p>
                    <ExDateForm issues={run.issues} hidden={hidden} onSaved={onFixed} />
                    <div className="flex flex-wrap gap-x-4">
                      {first.income_id && (
                        <button
                          type="button"
                          onClick={() => onShow(first.income_id!)}
                          className={LINK}
                        >
                          Ver o primeiro no histórico
                        </button>
                      )}
                      {run.count === 1 && first.income_id && (
                        <button
                          type="button"
                          onClick={() => setEditingIncome(first.income_id)}
                          className={LINK}
                        >
                          Editar o pagamento
                        </button>
                      )}
                      {rights ? (
                        run.difference.startsWith("-") && (
                          <Link href="/importar" className={LINK}>
                            Enviar o extrato de novo
                          </Link>
                        )
                      ) : (
                        <button
                          type="button"
                          onClick={() =>
                            setAdding({
                              ...missingTrade(run.difference),
                              currency: first.currency,
                            })
                          }
                          className={LINK}
                        >
                          {missingTrade(run.difference).side === "buy"
                            ? "Lançar a compra que falta"
                            : "Lançar a venda que falta"}
                        </button>
                      )}
                      {!rights && missingTrade(run.difference).side === "buy" && <SearchEvents />}
                      {run.issues.every((issue) => issue.fingerprint) && (
                        <button
                          type="button"
                          disabled={confirming}
                          onClick={() => confirm(run.issues)}
                          aria-label={`Está certo: ${run.count === 1 ? "o pagamento" : `os ${run.count} pagamentos`} de ${period}`}
                          className={LINK}
                        >
                          Está certo
                        </button>
                      )}
                    </div>
                    {run.count > 1 && (
                      <details className="text-sm">
                        <summary className="text-brand cursor-pointer font-semibold">
                          Editar um pagamento por vez
                        </summary>
                        <ul className="mt-1 flex flex-wrap gap-x-4">
                          {run.issues
                            .filter((issue) => issue.income_id)
                            .map((issue) => (
                              <li key={issue.income_id}>
                                <button
                                  type="button"
                                  onClick={() => setEditingIncome(issue.income_id)}
                                  className={LINK}
                                >
                                  {formatDate(issue.pay_date ?? "")} (extrato{" "}
                                  {formatQuantity(issue.quantity ?? "0", hidden)})
                                </button>
                              </li>
                            ))}
                        </ul>
                      </details>
                    )}
                  </li>
                );
              })}
            </ol>
          </li>
        )}
      </ul>
      {error && (
        <p role="alert" className="text-sm font-semibold">
          {error}
        </p>
      )}
      <p className="text-sm">
        &quot;Está certo&quot; esconde o aviso que você conferiu (na nota ou no extrato) até o
        lançamento mudar.
      </p>
      <Modal open={adding !== null} onClose={() => setAdding(null)} title={`Lançar ${ticker}`} wide>
        {adding !== null && (
          <RevealGate hidden={hidden}>
            <p className="bg-mist mb-4 rounded-xl p-3 text-sm">
              A quantidade é a diferença encontrada. Informe a data e o preço de quando aconteceu,
              como na nota de corretagem.
            </p>
            <TradeForm
              trade={null}
              prefill={{ ticker, unitPrice: null, date: "", ...adding }}
              onSaved={async () => {
                setAdding(null);
                await onFixed();
              }}
            />
          </RevealGate>
        )}
      </Modal>
      <Modal
        open={editingIncome !== null}
        onClose={() => setEditingIncome(null)}
        title={`Editar provento de ${ticker}`}
      >
        {editingIncome !== null && (
          <RevealGate hidden={hidden}>
            <IncomeEditor
              key={editingIncome}
              id={editingIncome}
              onChanged={async () => {
                setEditingIncome(null);
                await onFixed();
              }}
            />
          </RevealGate>
        )}
      </Modal>
      <Modal
        open={joining !== null}
        onClose={() => setJoining(null)}
        title={joining ? `${joining.ticker}: ${describeIssue(joining).title}` : ""}
        wide
      >
        {joining && (
          <TickerChange
            issue={joining}
            onFixed={async () => {
              setJoining(null);
              await onFixed();
            }}
          />
        )}
      </Modal>
    </section>
  );
}

/** Quantidade a menos também vem de bonificação ou desdobro que o extrato não trouxe (ADR 0031). */
function SearchEvents() {
  return (
    <Link href="/lancamentos#eventos" className={LINK}>
      Buscar evento que falta
    </Link>
  );
}

/**
 * A data com dos proventos do extrato (o extrato da B3 só traz o pagamento): com ela, a
 * conferência olha a posição na data certa. Cada pagamento tem a sua data com, então o
 * formulário só aparece quando o trecho tem um pagamento ou vários pagos no mesmo dia (o
 * dividendo e o JCP de uma mesma data com costumam sair juntos). Nos outros trechos vale
 * "Editar um pagamento por vez" ou "Buscar proventos na B3" (traz a de cada um).
 */
function ExDateForm({
  issues,
  hidden,
  onSaved,
}: {
  issues: PortfolioIssue[];
  hidden: boolean;
  onSaved: () => Promise<void>;
}) {
  const [day, setDay] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const ids = issues.flatMap((issue) => (issue.income_id ? [issue.income_id] : []));
  const payDay = issues[0]?.pay_date ?? null;
  const sameDay = issues.every((issue) => issue.pay_date === payDay);
  if (hidden || ids.length !== issues.length || !sameDay || issues.some((i) => i.ex_date)) {
    return null;
  }

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!day) {
      setMessage("Informe a data com.");
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      for (const id of ids) await setIncomeExDate(id, day);
      await onSaved();
    } catch (failure) {
      setMessage(failure instanceof Error ? failure.message : "Não foi possível gravar.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form
      onSubmit={save}
      aria-label="Informar a data com"
      className="mt-1 flex flex-wrap items-end gap-2"
    >
      <label className="flex flex-col gap-1 text-sm font-medium">
        Data com
        <input
          type="date"
          value={day}
          max={payDay ?? undefined}
          onChange={(event) => setDay(event.target.value)}
          className="border-line bg-surface text-ink min-h-11 rounded-lg border px-3"
        />
      </label>
      <button type="submit" disabled={busy} className={LINK}>
        Salvar a data com
      </button>
      {ids.length > 1 && (
        <p className="text-muted basis-full text-sm">
          Vale para os {ids.length} pagamentos de {formatDate(payDay ?? "")}.
        </p>
      )}
      <p role="alert" className="basis-full text-sm font-semibold empty:hidden">
        {message ?? ""}
      </p>
    </form>
  );
}
