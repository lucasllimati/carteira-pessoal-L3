"use client";

import { useState } from "react";

import { BTN_SECONDARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import * as api from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { count } from "@/lib/plural";

/** Compara os investimentos que o banco mostra com os do app. Só lê, e só quando a pessoa pede. */
export function InvestmentsCheck({ hidden }: { hidden: boolean }) {
  const [found, setFound] = useState<api.BankInvestments | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const check = async () => {
    setBusy(true);
    setError("");
    try {
      setFound(await api.compareBankInvestments());
    } catch (err) {
      setFound(null);
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <section aria-labelledby="conferir-investimentos" className={CARD}>
      <div>
        <h2 id="conferir-investimentos" className={CARD_TITLE}>
          Conferir os investimentos
        </h2>
        <p className={SUBTITLE}>
          Compara as quantidades que o banco mostra com as suas posições e lista só o que difere.
          Nada é mudado.
        </p>
      </div>
      <button
        type="button"
        disabled={busy}
        onClick={() => void check()}
        className={`${BTN_SECONDARY} self-start`}
      >
        {busy ? "Comparando…" : "Comparar agora"}
      </button>
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      <div role="status">{found && <InvestmentsResult data={found} hidden={hidden} />}</div>
    </section>
  );
}

const quantity = (value: string) => value.replace(".", ",");

export function InvestmentsResult({
  data,
  hidden,
}: {
  data: api.BankInvestments;
  hidden: boolean;
}) {
  const total = data.same + data.different.length;
  if (total + data.uncompared.length === 0) {
    return <p className="text-sm">O banco não mostrou nenhum investimento nessas conexões.</p>;
  }
  return (
    <div className="flex flex-col gap-4 text-sm">
      {total > 0 && (
        <p className="font-medium">
          {data.different.length === 0
            ? `Tudo igual: ${count(data.same, "ativo confere", "ativos conferem")}.`
            : `${count(data.different.length, "ativo difere", "ativos diferem")} de ${total}.`}
        </p>
      )}
      {data.different.length > 0 && (
        <>
          <ul className="divide-line divide-y">
            {data.different.map((item) => (
              <li key={item.code} className="flex flex-wrap justify-between gap-x-4 py-2">
                <span className="min-w-0 font-semibold break-words">
                  {item.code}
                  {item.name !== item.code && (
                    <span className="text-muted font-normal"> · {item.name}</span>
                  )}
                </span>
                <span className="tabular-nums">
                  {hidden
                    ? "quantidades diferentes"
                    : `banco ${quantity(item.bank_quantity)} · app ${quantity(item.app_quantity)}`}
                </span>
              </li>
            ))}
          </ul>
          <p className="text-muted">
            Se o app tem mais, parte pode estar em outra corretora. Se tem menos, falta uma compra:
            importe o extrato da B3 ou lance em Compras e vendas.
          </p>
        </>
      )}
      {data.uncompared.length > 0 && (
        <div>
          <h3 className="font-semibold">Para conferir a olho</h3>
          <p className="text-muted">Sem código da bolsa ou CNPJ de fundo, o app não compara.</p>
          <ul className="divide-line divide-y">
            {data.uncompared.map((item, index) => (
              <li key={index} className="flex justify-between gap-4 py-2">
                <span className="min-w-0 break-words">{item.name}</span>
                <span className="tabular-nums">
                  {item.balance ? formatMoney(item.balance, item.currency, hidden) : "sem saldo"}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
