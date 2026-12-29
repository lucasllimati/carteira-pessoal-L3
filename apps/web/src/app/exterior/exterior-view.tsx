"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { Pulse } from "@/components/card";
import { useConfirm } from "@/components/confirm-dialog";
import { SignedMoney } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { usePortfolio } from "@/components/portfolio-provider";
import {
  BTN_LINK,
  BTN_PRIMARY,
  CARD,
  CARD_TITLE,
  KPI_3,
  KPI_LABEL,
  NOTICE,
  ROW_ACTION,
  ROW_QUIET,
  SUBTITLE,
  TILE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { subtractMoney, sumMoney } from "@/lib/decimal";
import { averagePaid, conversionCosts, rateText } from "@/lib/dollar-account";
import { entryOf } from "@/lib/entry-name";
import { formatDate, formatMoney, isNegative } from "@/lib/format";
import { count } from "@/lib/plural";

import { ConversionForm } from "./conversion-form";
import { DollarChart } from "./dollar-chart";

const HIDDEN = "••••";

/** O dinheiro no exterior: as conversões, o saldo em dólar, o que custou e o que rendeu. */
export function ExteriorView() {
  const { hidden, quotes } = usePortfolio();
  const load = useCallback(() => api.getDollarAccount(quotes), [quotes]);
  const { state, reload } = useResource(load);
  /** `null` fechado, `"new"` nova, ou a conversão aberta para editar. */
  const [editing, setEditing] = useState<api.Conversion | "new" | null>(null);
  const [linking, setLinking] = useState<api.Conversion | null>(null);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const ask = useConfirm();

  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  if (state.kind === "loading") {
    return <Pulse label="Montando a conta em dólar…" className="bg-surface h-96 rounded-2xl" />;
  }

  async function run(action: () => Promise<unknown>, done: string) {
    try {
      await action();
      await reload();
      setMessage({ ok: true, text: done });
    } catch (failure) {
      const text = failure instanceof Error ? failure.message : "Não deu certo.";
      setMessage({ ok: false, text });
    }
  }

  async function save(body: api.ConversionInput) {
    if (editing === "new") await api.createConversion(body);
    else if (editing) await api.updateConversion(editing.id, body);
    setEditing(null);
    await reload();
    setMessage({ ok: true, text: "Conversão salva." });
  }

  async function remove(item: api.Conversion) {
    const question = `Apagar a conversão de ${formatDate(item.converted_on)}? O saldo é refeito sem ela.`;
    if (!(await ask(question, { confirmLabel: "Apagar", title: "Apagar conversão" }))) return;
    await run(() => api.deleteConversion(item.id), "Conversão apagada.");
  }

  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Exterior e dólar</h1>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted max-w-2xl text-sm">
          Lance cada conversão de reais em dólares. Ela enche um saldo, e as suas compras gastam
          dele. Nada aqui muda o imposto.
        </p>
        <button type="button" onClick={() => setEditing("new")} className={BTN_PRIMARY}>
          Nova conversão
        </button>
      </div>
      <p
        role={message?.ok === false ? "alert" : "status"}
        className={`text-sm empty:hidden ${message?.ok === false ? "text-loss" : "text-gain"}`}
      >
        {message?.text ?? ""}
      </p>
      <AccountReport
        account={state.data}
        hidden={hidden}
        onEdit={setEditing}
        onRemove={(item) => void remove(item)}
        onLink={setLinking}
        onUnlink={(item) =>
          void run(() => api.unlinkConversion(item.id), "Conversão solta do banco.")
        }
      />
      <Modal
        open={editing !== null}
        onClose={() => setEditing(null)}
        title={editing === "new" ? "Nova conversão" : "Editar conversão"}
      >
        <ConversionForm saved={editing === "new" ? null : editing} onSave={save} />
      </Modal>
      <Modal open={linking !== null} onClose={() => setLinking(null)} title="Ligar ao banco">
        {linking && (
          <EntryChoice
            conversion={linking}
            hidden={hidden}
            onPick={(entry) => {
              setLinking(null);
              void run(() => api.linkConversion(linking.id, entry), "Conversão ligada ao banco.");
            }}
          />
        )}
      </Modal>
    </div>
  );
}

function EntryChoice({
  conversion,
  hidden,
  onPick,
}: {
  conversion: api.Conversion;
  hidden: boolean;
  onPick: (entry: string) => void;
}) {
  const load = useCallback(() => api.getConversionEntries(conversion.id), [conversion.id]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading") return <p role="status">Procurando no banco…</p>;
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  if (state.data.length === 0) {
    return (
      <p className="text-sm">
        Nenhum lançamento de {formatMoney(conversion.brl, "BRL", hidden)} perto de{" "}
        {formatDate(conversion.converted_on)}. O valor precisa ser o mesmo do banco.
      </p>
    );
  }
  return (
    <>
      <p className="text-muted text-sm">
        O lançamento deixa de contar como gasto ou renda e fica conferido.
      </p>
      <ul className="divide-line divide-y text-sm">
        {state.data.map((entry) => (
          <li key={entry.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
            <span className="min-w-0">
              <span className="block font-medium break-words">{entryOf(entry).name}</span>
              <span className="text-muted">
                {formatDate(entry.posted_on)} · {formatMoney(entry.amount, "BRL", hidden)}
              </span>
            </span>
            <button type="button" onClick={() => onPick(entry.id)} className={ROW_ACTION}>
              É este<span className="sr-only">: {entryOf(entry).name}</span>
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

export function AccountReport({
  account,
  hidden,
  onEdit,
  onRemove,
  onLink,
  onUnlink,
}: {
  account: api.DollarAccount;
  hidden: boolean;
  onEdit: (item: api.Conversion) => void;
  onRemove: (item: api.Conversion) => void;
  onLink: (item: api.Conversion) => void;
  onUnlink: (item: api.Conversion) => void;
}) {
  const { conversions, result } = account;
  const reais = (value: string | null) =>
    value === null ? "—" : formatMoney(value, "BRL", hidden);
  const dollars = (value: string) => formatMoney(value, "USD", hidden);
  const mine = (rate: string | null) => (hidden && rate !== null ? HIDDEN : rateText(rate));
  const costs = conversionCosts(conversions);
  const missing = Number(account.missing_usd) > 0;

  if (conversions.length === 0 && account.points.length === 0) {
    return (
      <section className={CARD}>
        <h2 className={CARD_TITLE}>Comece pela primeira conversão</h2>
        <p className="text-sm">
          Pegue o comprovante da corretora: quanto saiu do banco, o IOF, a taxa e quantos dólares
          chegaram. O app mostra quanto cada dólar custou de verdade.
        </p>
      </section>
    );
  }

  const tiles: [string, string, string][] = [
    [
      "Em ativos",
      dollars(account.invested_usd),
      account.quotes_requested ? "pela cotação" : "pelo custo",
    ],
    ["Saldo parado", dollars(account.balance_usd), "o que sobrou para comprar"],
    [
      "Dólar médio que você pagou",
      mine(averagePaid(conversions)),
      account.rate === null
        ? "com IOF e taxa"
        : `oficial de ${formatDate(account.rate_date ?? "")}: ${rateText(account.rate)}`,
    ],
    ["IOF e taxa pagos", reais(sumMoney([costs.iof, costs.fee])), "nas conversões"],
    ["Imposto retido lá fora", reais(account.withheld_brl), "nos proventos, pelo dólar do dia"],
    ["Imposto daqui, estimado", reais(account.tax_brl), "de 2024 até hoje"],
  ];

  return (
    <>
      {missing && (
        <p className={NOTICE}>
          Faltam conversões: as suas compras gastaram {dollars(account.missing_usd)} a mais do que
          você lançou. Lance as que faltam para ver o resultado.
        </p>
      )}
      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {tiles.map(([label, value, hint]) => (
          <div key={label} className={TILE}>
            <dt className={KPI_LABEL}>{label}</dt>
            <dd className={KPI_3}>{value}</dd>
            <dd className="text-muted text-xs">{hint}</dd>
          </div>
        ))}
      </dl>

      {result && (
        <section aria-labelledby="ganho-de-verdade" className={CARD}>
          <div>
            <h2 id="ganho-de-verdade" className={CARD_TITLE}>
              Ganho de verdade
            </h2>
            <p className={SUBTITLE}>
              Você colocou {reais(result.put_in)} e hoje tem {reais(result.worth)}. Antes do imposto
              daqui.
            </p>
          </div>
          <dl className="divide-line divide-y text-sm">
            <Line name="Dos ativos e proventos" value={result.asset} hidden={hidden} />
            <Line name="Da variação do dólar" value={result.dollar} hidden={hidden} />
            <Line
              name="Custos das conversões"
              value={subtractMoney("0", result.costs)}
              hidden={hidden}
            />
            <Line name="Resultado" value={result.total} hidden={hidden} strong />
          </dl>
        </section>
      )}

      <DollarChart account={account} hidden={hidden} />

      <section aria-labelledby="conversoes" className={CARD}>
        <h2 id="conversoes" className={CARD_TITLE}>
          {conversions.length === 0
            ? "Conversões"
            : count(conversions.length, "conversão", "conversões")}
        </h2>
        {conversions.length === 0 ? (
          <p className="text-muted text-sm">Nenhuma conversão lançada nesta carteira.</p>
        ) : (
          <ul className="divide-line divide-y text-sm">
            {[...conversions].reverse().map((item) => (
              <ConversionRow
                key={item.id}
                item={item}
                hidden={hidden}
                onEdit={onEdit}
                onRemove={onRemove}
                onLink={onLink}
                onUnlink={onUnlink}
              />
            ))}
          </ul>
        )}
      </section>

      <div className="text-muted flex flex-col gap-1 text-sm">
        {!account.quotes_requested && (
          <p>Com as cotações desligadas, os ativos contam pelo que você pagou.</p>
        )}
        {account.quotes_requested && account.without_price > 0 && (
          <p>{count(account.without_price, "ativo está", "ativos estão")} sem cotação hoje.</p>
        )}
        {account.rate === null && (
          <p>Sem o dólar oficial do Banco Central agora: parte dos números em reais não aparece.</p>
        )}
        {account.other_dollars && (
          <p>
            Investimentos em dólar acompanhados pelo valor (renda fixa, caixa) ficam fora desta
            conta.
          </p>
        )}
        <p>
          O imposto usa o dólar oficial do dia de cada compra, não o que você pagou.{" "}
          <Link href="/imposto" className={BTN_LINK}>
            Ver o imposto do exterior
          </Link>
        </p>
      </div>
    </>
  );
}

function Line({
  name,
  value,
  hidden,
  strong = false,
}: {
  name: string;
  value: string;
  hidden: boolean;
  strong?: boolean;
}) {
  return (
    <div
      className={`flex items-baseline justify-between gap-4 py-2.5 ${strong ? "font-semibold" : ""}`}
    >
      <dt>{name}</dt>
      <dd className="tabular-nums">
        <SignedMoney amount={value} currency="BRL" hidden={hidden} />
      </dd>
    </div>
  );
}

function ConversionRow({
  item,
  hidden,
  onEdit,
  onRemove,
  onLink,
  onUnlink,
}: {
  item: api.Conversion;
  hidden: boolean;
  onEdit: (item: api.Conversion) => void;
  onRemove: (item: api.Conversion) => void;
  onLink: (item: api.Conversion) => void;
  onUnlink: (item: api.Conversion) => void;
}) {
  const reais = (value: string) => formatMoney(value, "BRL", hidden);
  const buying = item.side === "buy";
  const [from, to] = [reais(item.brl), formatMoney(item.usd, "USD", hidden)];
  const day = formatDate(item.converted_on);
  const better = item.cost !== null && isNegative(item.cost);
  const parts = [`IOF ${reais(item.iof)}`, `taxa ${reais(item.fee)}`];
  if (item.spread !== null) parts.push(`câmbio ${reais(item.spread)}`);
  return (
    <li className="flex flex-col gap-1 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span className="font-medium tabular-nums">
          {buying ? `${from} → ${to}` : `${to} → ${from}`}
        </span>
        <span className="text-muted">
          {day}
          {item.institution ? ` · ${item.institution}` : ""}
        </span>
      </div>
      <p>
        {buying ? "Cada dólar custou" : "Cada dólar rendeu"}{" "}
        {hidden ? HIDDEN : rateText(item.paid_rate)}
        {item.official_rate !== null && ` (oficial: ${rateText(item.official_rate)})`}
      </p>
      <p className="text-muted">
        {item.cost !== null &&
          `${better ? "Saiu melhor que o oficial em" : "Custou a mais"} ${reais(better ? item.cost.slice(1) : item.cost)}: `}
        {parts.join(", ")}
      </p>
      <div className="flex flex-wrap gap-2 pt-1">
        {item.entry_id === null ? (
          <button type="button" onClick={() => onLink(item)} className={ROW_ACTION}>
            Ligar ao banco<span className="sr-only">: conversão de {day}</span>
          </button>
        ) : (
          <button type="button" onClick={() => onUnlink(item)} className={ROW_QUIET}>
            Ligada ao banco: soltar<span className="sr-only"> a conversão de {day}</span>
          </button>
        )}
        <button type="button" onClick={() => onEdit(item)} className={ROW_ACTION}>
          Editar<span className="sr-only"> a conversão de {day}</span>
        </button>
        <button type="button" onClick={() => onRemove(item)} className={ROW_QUIET}>
          Apagar<span className="sr-only"> a conversão de {day}</span>
        </button>
      </div>
    </li>
  );
}
