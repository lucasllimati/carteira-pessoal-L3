"use client";

import { useCallback, useState } from "react";

import { SignedMoney } from "@/components/finance";
import { Modal } from "@/components/modal";
import {
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  KPI_2,
  KPI_LABEL,
  NOTICE,
  ROW_LINK,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { BankBoxes, Holding } from "@/lib/api";
import {
  type BoxDraft,
  boxesOf,
  canBeBox,
  cdiOf,
  checkRates,
  draftFromBank,
  groupBoxes,
  type RateCheck,
  rateText,
  seenOn,
  valueToday,
  yieldToday,
} from "@/lib/boxes";
import { sumMoney } from "@/lib/decimal";
import { formatDate, formatMoney } from "@/lib/format";
import { count } from "@/lib/plural";
import { whenFree } from "@/lib/when-free";

import { BoxBalanceForm, BoxForm } from "./box-form";

type Open =
  | { kind: "edit"; box: Holding | null; start?: Partial<BoxDraft> }
  | { kind: "balance"; box: Holding; amount: string };

/** As caixinhas da pessoa, com o valor de hoje pela taxa, e o total que o banco mostra. */
export function BoxesCard({
  holdings,
  hidden,
  onChanged,
  onDetail,
}: {
  holdings: Holding[];
  hidden: boolean;
  /** Abre o investimento: rendimento por mês, gráfico, movimentos e excluir. */
  onDetail: (box: Holding) => void;
  onChanged: () => Promise<void>;
}) {
  // O total do banco é um extra: sem Open Finance, ou se falhar, o cartão segue sem ele.
  const load = useCallback(() => whenFree(api.getBankBoxes), []);
  const { state, reload } = useResource(load);
  const [open, setOpen] = useState<Open | null>(null);
  const bank = state.kind === "ready" ? state.data : [];
  const close = () => setOpen(null);
  const done = async () => {
    await onChanged();
    close();
  };
  return (
    <>
      <BoxesSummary
        boxes={boxesOf(holdings)}
        bank={bank}
        hidden={hidden}
        onOpen={setOpen}
        onDetail={onDetail}
        onRead={async () => {
          await api.syncBanks(false);
          await reload();
        }}
      />
      <Modal
        open={open !== null}
        onClose={close}
        title={
          open?.kind === "balance"
            ? `Atualizar ${open.box.name}`
            : open?.box
              ? `Editar ${open.box.name}`
              : "Nova caixinha"
        }
      >
        {open?.kind === "balance" && (
          <BoxBalanceForm box={open.box} amount={open.amount} onSaved={done} />
        )}
        {open?.kind === "edit" && (
          <BoxForm box={open.box} existing={canBeBox(holdings)} start={open.start} onSaved={done} />
        )}
      </Modal>
    </>
  );
}

export function BoxesSummary({
  boxes,
  bank,
  hidden,
  onOpen,
  onDetail,
  onRead,
}: {
  boxes: Holding[];
  onDetail: (box: Holding) => void;
  bank: BankBoxes[];
  hidden: boolean;
  onOpen: (open: Open) => void;
  onRead: () => Promise<void>;
}) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const groups = groupBoxes(boxes);
  return (
    <section aria-labelledby="caixinhas" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="caixinhas" className={CARD_TITLE}>
            Caixinhas
          </h2>
          <p className={SUBTITLE}>
            Caixinha, cofrinho ou porquinho, de qualquer banco, acompanhados como investimento.
            Entre uma atualização e outra, o app estima o valor pela taxa, antes do imposto.
          </p>
        </div>
        <button
          type="button"
          onClick={() => onOpen({ kind: "edit", box: null })}
          className={BTN_SECONDARY}
        >
          Nova caixinha
        </button>
      </div>
      {boxes.length > 0 && (
        <>
          <p>
            <span className={`${KPI_LABEL} block`}>Total hoje, estimado</span>
            <span className={KPI_2}>{money(sumMoney(boxes.map(valueToday)))}</span>
          </p>
          {groups.map((group) => (
            <div key={group.institution}>
              {(groups.length > 1 || group.institution !== "Nubank") && (
                <h3 className="text-muted flex justify-between gap-3 text-sm font-semibold">
                  <span className="min-w-0 break-words">{group.institution}</span>
                  <span className="shrink-0 tabular-nums">{money(group.total)}</span>
                </h3>
              )}
              <ul className="divide-line divide-y">
                {group.boxes.map((box) => (
                  <BoxRow
                    key={box.id}
                    box={box}
                    hidden={hidden}
                    onOpen={onOpen}
                    onDetail={onDetail}
                  />
                ))}
              </ul>
            </div>
          ))}
        </>
      )}
      {boxes.length === 0 && bank.length === 0 && (
        <p className={NOTICE}>
          Nenhuma ainda. Crie a primeira com o valor que o app do banco mostra hoje. Se você já a
          acompanha em Renda fixa, dá para aproveitar o cadastro.
        </p>
      )}
      {bank.length > 0 && (
        <BankTotals
          checks={checkRates(boxes, bank)}
          hidden={hidden}
          onRead={onRead}
          onOpen={onOpen}
        />
      )}
    </section>
  );
}

/** Uma caixinha, como um investimento: quanto vale, quanto rendeu e o que dá para fazer. */
function BoxRow({
  box,
  hidden,
  onOpen,
  onDetail,
}: {
  box: Holding;
  hidden: boolean;
  onOpen: (open: Open) => void;
  onDetail: (box: Holding) => void;
}) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <li className="flex flex-col gap-1 py-3 text-sm">
      <div className="flex items-baseline justify-between gap-3">
        <span className="min-w-0 text-base font-medium break-words">{box.name}</span>
        <span className="shrink-0 text-base font-semibold tabular-nums">
          {money(valueToday(box))}
        </span>
      </div>
      {box.description && <p className="break-words">{box.description}</p>}
      <p className="flex flex-wrap gap-x-1.5">
        <span>Rendeu</span>
        <SignedMoney amount={yieldToday(box)} currency="BRL" hidden={hidden} />
        <span className="text-muted">
          {[
            "",
            rateText(cdiOf(box)),
            box.is_emergency_reserve && "reserva de emergência",
            box.as_of
              ? `você informou ${money(box.current_value)} em ${formatDate(box.as_of)}`
              : `começou com ${money(box.current_value)}`,
          ]
            .filter((part) => part !== false)
            .join(" · ")}
        </span>
      </p>
      <div className="-ml-3 flex flex-wrap gap-x-2">
        {!hidden && (
          <button
            type="button"
            onClick={() => onOpen({ kind: "balance", box, amount: valueToday(box) })}
            className={ROW_LINK}
          >
            Atualizar saldo<span className="sr-only"> de {box.name}</span>
          </button>
        )}
        <button type="button" onClick={() => onDetail(box)} className={ROW_LINK}>
          Ver histórico<span className="sr-only"> de {box.name}</span>
        </button>
        <button type="button" onClick={() => onOpen({ kind: "edit", box })} className={ROW_LINK}>
          Editar<span className="sr-only"> {box.name}</span>
        </button>
      </div>
    </li>
  );
}

function BankTotals({
  checks,
  hidden,
  onRead,
  onOpen,
}: {
  checks: RateCheck[];
  hidden: boolean;
  onRead: () => Promise<void>;
  onOpen: (open: Open) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section aria-labelledby="no-nubank" className="bg-mist flex flex-col gap-3 rounded-xl p-4">
      <div>
        <h3 id="no-nubank" className="font-semibold">
          No Nubank, em {formatDate(seenOn(checks[0].bank))}
        </h3>
        <p className="text-muted text-sm">
          O banco manda o total por taxa, sem o nome da caixinha. Para acompanhar, dê um nome ao que
          é seu. Um CDB comum do Nubank entra junto.
        </p>
      </div>
      <ul className="flex flex-col gap-3 text-sm">
        {checks.map((check) => (
          <li key={check.bank.cdi_pct ?? "none"}>
            <div className="flex items-baseline justify-between gap-3">
              <span className="font-medium">
                {rateText(check.bank.cdi_pct)}
                <span className="text-muted font-normal">
                  {" "}
                  · {count(check.bank.deposits, "depósito", "depósitos")}
                </span>
              </span>
              <span className="shrink-0 font-semibold tabular-nums">{money(check.bank.gross)}</span>
            </div>
            <p className="text-muted">
              {money(check.bank.net)} já sem o imposto
              {!hidden && ` · ${verdict(check, money)}`}
            </p>
            {!hidden && !check.matches && check.boxes.length === 1 && (
              <button
                type="button"
                onClick={() =>
                  onOpen({ kind: "balance", box: check.boxes[0], amount: check.bank.gross })
                }
                className={ROW_LINK}
              >
                Usar este saldo em {check.boxes[0].name}
              </button>
            )}
            {!hidden && !check.matches && !check.gap.startsWith("-") && (
              <button
                type="button"
                onClick={() => onOpen({ kind: "edit", box: null, start: draftFromBank(check) })}
                className={check.boxes.length === 0 ? `${BTN_SECONDARY} mt-2` : ROW_LINK}
              >
                {check.boxes.length === 0
                  ? "Acompanhar como caixinha"
                  : "Criar outra com o que falta"}
                <span className="sr-only"> ({rateText(check.bank.cdi_pct)})</span>
              </button>
            )}
          </li>
        ))}
      </ul>
      {error && (
        <p role="alert" className="text-loss text-sm">
          {error}
        </p>
      )}
      <button
        type="button"
        disabled={busy}
        onClick={() => void run(onRead)}
        className={`${ROW_LINK} self-start`}
      >
        {busy ? "Aguarde…" : "Ler o banco de novo"}
      </button>
    </section>
  );
}

function verdict(check: RateCheck, money: (value: string) => string): string {
  if (check.boxes.length === 0) return "nenhuma caixinha sua com esta taxa";
  if (check.matches) return "bate com as suas caixinhas";
  const more = !check.gap.startsWith("-");
  const gap = money(check.gap.replace("-", ""));
  return more ? `faltam ${gap} nas suas caixinhas` : `suas caixinhas têm ${gap} a mais`;
}
