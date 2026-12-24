"use client";

import { CopyButton } from "@/components/copy-button";
import { CARD, CARD_TITLE } from "@/components/ui";
import type { ForeignHolding } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import { formatMoney, formatQuantity } from "@/lib/format";

/** Valor como o programa da Receita aceita colar: "1234,56". */
const typed = (value: string) => value.replace(".", ",");

/**
 * Bens e Direitos do exterior (caso exterior-002): grupo 03, código 01, o país e o custo
 * em reais de cada compra pela PTAX de venda do dia, com o dólar ao lado para conferir.
 */
export function ForeignAssetsCard({
  holdings,
  year,
  confirmed,
  hidden,
}: {
  holdings: ForeignHolding[];
  year: number;
  /** False: o código é o da última tabela conferida. */
  confirmed: boolean;
  hidden: boolean;
}) {
  return (
    <section aria-labelledby="exterior-bens" className={CARD}>
      <h2 id="exterior-bens" className={CARD_TITLE}>
        Bens e Direitos do exterior
      </h2>
      <p className="text-muted max-w-prose text-sm">
        O que lançar para cada ativo em dólar. O valor em reais é o custo de cada compra pela PTAX
        de venda do dia dela; não muda com o dólar de hoje.
      </p>
      {!confirmed && (
        <p className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
          A tabela de códigos do programa de {year + 1} ainda não foi conferida aqui: o código
          mostrado é o da última tabela conferida.
        </p>
      )}
      <ul className="flex flex-col gap-4">
        {holdings.map((item) => (
          <Holding key={item.ticker} item={item} year={year} hidden={hidden} />
        ))}
      </ul>
      <p className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
        Ações do exterior vão no grupo 03, código 01, com o país. Para ETF e REIT o código pode ser
        outro: confira com um contador.
      </p>
      <p className="text-muted text-xs">
        Ativo comprado e vendido dentro do ano não aparece aqui: o resultado dele está em Vendas.
      </p>
    </section>
  );
}

function Holding({ item, year, hidden }: { item: ForeignHolding; year: number; hidden: boolean }) {
  const code = item.group !== null && item.code !== null ? `${item.group}.${item.code}` : null;
  return (
    <li className="border-line flex flex-col gap-3 rounded-xl border p-4">
      <h3 className="font-semibold">
        {item.ticker}{" "}
        <span className="text-muted text-sm font-normal">{CLASS_LABEL[item.asset_class]}</span>
      </h3>
      <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
        <div className="flex flex-col gap-1">
          <dt className="text-muted">Grupo e código</dt>
          <dd>
            {code === null ? (
              <span className="text-muted">Tabela de {year} ainda não conferida</span>
            ) : (
              <>
                <span className="font-semibold">
                  Grupo {item.group}, código {item.code}
                </span>{" "}
                <span className="text-muted">{item.code_label}</span>
              </>
            )}
          </dd>
        </div>
        <div className="flex flex-col gap-1">
          <dt className="text-muted">Localização (país)</dt>
          <dd className="flex items-center gap-2">
            {item.country}
            <CopyButton text={item.country} label={`Copiar país de ${item.ticker}`} />
          </dd>
        </div>
        <div className="flex flex-col gap-1">
          <dt className="text-muted">Negociado em bolsa</dt>
          <dd className="flex items-center gap-2">
            Sim, código {item.ticker}
            <CopyButton text={item.ticker} label={`Copiar código de negociação ${item.ticker}`} />
          </dd>
        </div>
        <Situation
          label={`Situação em 31/12/${year - 1}`}
          brl={item.cost_before_brl}
          usd={item.cost_before_usd}
          quantity={item.quantity_before}
          ticker={item.ticker}
          hidden={hidden}
        />
        <Situation
          label={`Situação em 31/12/${year}`}
          brl={item.cost_brl}
          usd={item.cost_usd}
          quantity={item.quantity}
          ticker={item.ticker}
          hidden={hidden}
        />
      </dl>
      <div className="flex flex-col gap-1">
        <p className="text-muted text-sm">Discriminação</p>
        <div className="bg-mist/60 flex items-start justify-between gap-3 rounded-xl p-3 text-sm">
          <p>{hidden ? "Descrição oculta." : item.description}</p>
          <CopyButton
            text={item.description}
            label={`Copiar discriminação de ${item.ticker}`}
            hidden={hidden}
          />
        </div>
      </div>
      {item.cost_pending && (
        <p className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
          Falta uma compra ou o custo de uma bonificação deste ativo: a quantidade e o custo podem
          estar menores do que os reais.
        </p>
      )}
    </li>
  );
}

function Situation({
  label,
  brl,
  usd,
  quantity,
  ticker,
  hidden,
}: {
  label: string;
  brl: string;
  usd: string;
  quantity: string;
  ticker: string;
  hidden: boolean;
}) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-muted">{label}</dt>
      <dd className="flex items-center gap-2 font-semibold tabular-nums">
        {formatMoney(brl, "BRL", hidden)}
        <CopyButton
          text={typed(brl)}
          label={`Copiar ${label.toLowerCase()} de ${ticker}`}
          hidden={hidden}
        />
      </dd>
      <dd className="text-muted text-xs tabular-nums">
        em dólar: {formatMoney(usd, "USD", hidden)}
      </dd>
      <dd className="text-muted text-xs">{formatQuantity(quantity, hidden)} em carteira</dd>
    </div>
  );
}
