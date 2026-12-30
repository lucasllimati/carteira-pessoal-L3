"use client";

import { StatRow } from "@/components/charts/stat-row";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { Holding } from "@/lib/api";
import { toCents } from "@/lib/decimal";
import { FGC_LIMIT, FGC_SOURCE, fgcCoverage, type FgcItem } from "@/lib/fgc";
import { formatMoney, toChartNumber } from "@/lib/format";
import { CARD } from "@/components/ui";

/** Quanto está em cada banco emissor contra o limite do FGC. Nada é gravado. */
export function FgcCard({ holdings, hidden }: { holdings: Holding[]; hidden: boolean }) {
  const accounts = useResource(api.listFinanceAccounts);
  const result = fgcCoverage(holdings, accounts.state.kind === "ready" ? accounts.state.data : []);
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const over = [...result.groups, ...result.noIssuer].filter((g) => toCents(g.excess) > 0).length;
  const near = result.groups.filter((g) => g.near).length;
  // Oculto, nem a ordem por valor nem o aviso de excesso podem entregar quanto há.
  const groups = hidden
    ? [...result.groups].sort((a, b) => a.issuer.localeCompare(b.issuer, "pt-BR"))
    : result.groups;
  const noIssuer = hidden
    ? [...result.noIssuer].sort((a, b) => a.label.localeCompare(b.label, "pt-BR"))
    : result.noIssuer;
  if (result.groups.length + result.noIssuer.length + result.unclear.length === 0) return null;

  return (
    <section aria-labelledby="fgc" className={CARD}>
      <div>
        <h2 id="fgc" className="font-display text-lg font-semibold">
          Cobertura do FGC
        </h2>
        <p className="text-muted text-sm">
          O Fundo Garantidor de Créditos cobre até {formatMoney(FGC_LIMIT, "BRL")} por pessoa em
          cada banco ou conglomerado, com teto de R$ 1 milhão a cada 4 anos.{" "}
          <a href={FGC_SOURCE} target="_blank" rel="noreferrer" className="text-brand underline">
            Regra no site do FGC
          </a>
          .
        </p>
      </div>
      <StatRow
        stats={[
          { label: "Dentro do limite", value: money(result.protected), note: "nos bancos abaixo" },
          {
            label: "Acima do limite",
            value: hidden ? "Oculto" : over === 0 ? "Nenhum" : `${over} para olhar`,
            note: !hidden && near > 0 ? `${near} perto do limite` : undefined,
          },
          {
            label: "Fora da garantia",
            value: money(result.outside),
            note: "Tesouro, fundos, CRI…",
          },
        ]}
      />
      {accounts.state.kind === "error" && (
        <p role="alert" className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
          As contas de Finanças não carregaram, então ficaram de fora.{" "}
          <button type="button" onClick={() => void accounts.reload()} className="underline">
            Tentar de novo
          </button>
        </p>
      )}
      {!hidden && result.aboveCeiling && (
        <p className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
          A soma protegida passa do teto de R$ 1 milhão em 4 anos.
        </p>
      )}
      {groups.length > 0 && (
        <ul className="flex flex-col gap-3">
          {groups.map((group) => (
            <Bank
              key={group.issuer}
              name={group.issuer}
              total={group.total}
              excess={group.excess}
              near={group.near}
              hidden={hidden}
            />
          ))}
        </ul>
      )}
      {noIssuer.length > 0 && (
        <div className="flex flex-col gap-3">
          <p className="text-muted text-sm">
            Sem o banco no nome, cada um aparece sozinho. Para somar por banco, renomeie como “CDB -
            Banco X S/A”.
          </p>
          <ul className="flex flex-col gap-3">
            {noIssuer.map((item, index) => (
              <Bank
                key={`${item.label}-${index}`}
                name={item.label}
                total={item.value}
                excess={item.excess}
                hidden={hidden}
              />
            ))}
          </ul>
        </div>
      )}
      {result.unclear.length > 0 && <Unclear items={result.unclear} hidden={hidden} />}
      {result.boxes > 0 && (
        <p className="text-muted text-sm">
          As caixinhas entram no banco delas como RDB ou CDB, que é o comum. Se alguma for de fundo
          ou Tesouro, escreva isso na descrição dela e ela sai da soma.
        </p>
      )}
      <p className="text-muted text-xs">
        Usa o último saldo informado. O app não sabe quais bancos são do mesmo conglomerado (eles
        dividem um limite só) nem se a conta é conjunta. Confira antes de decidir.
      </p>
    </section>
  );
}

function Bank({
  name,
  total,
  excess,
  near = false,
  hidden,
}: {
  name: string;
  total: string;
  excess: string;
  near?: boolean;
  hidden: boolean;
}) {
  const above = !hidden && toCents(excess) > 0;
  const width = hidden ? 0 : Math.min((toChartNumber(total) / toChartNumber(FGC_LIMIT)) * 100, 100);
  return (
    <li className="flex flex-col gap-1 text-sm">
      <p className="flex flex-wrap items-baseline justify-between gap-x-3">
        <span className="min-w-0 font-semibold break-words">{name}</span>
        <span className="tabular-nums">{formatMoney(total, "BRL", hidden)}</span>
      </p>
      <span aria-hidden="true" className="bg-mist h-1.5 rounded-full">
        <span
          className={`block h-full rounded-full ${above ? "bg-loss" : "bg-brand"}`}
          style={{ width: `${width}%` }}
        />
      </span>
      {!hidden && near && (
        <p className="text-warn-ink font-medium">
          Perto do limite: faltam poucos reais para os R$ 250 mil.
        </p>
      )}
      {above && (
        <p className="text-loss font-semibold">
          ! {formatMoney(excess, "BRL", hidden)} acima do limite
        </p>
      )}
    </li>
  );
}

function Unclear({ items, hidden }: { items: FgcItem[]; hidden: boolean }) {
  return (
    <details className="text-sm">
      <summary className="text-brand cursor-pointer font-medium">
        A conferir ({items.length}): o app não sabe se têm garantia
      </summary>
      <ul className="divide-line mt-2 divide-y">
        {items.map((item, index) => (
          <li key={`${item.label}-${index}`} className="flex justify-between gap-3 py-2">
            <span className="min-w-0 break-words">{item.label}</span>
            <span className="tabular-nums">{formatMoney(item.value, "BRL", hidden)}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}
