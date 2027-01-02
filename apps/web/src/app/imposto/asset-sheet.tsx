"use client";

import { TermHint } from "@/components/term-hint";
import Link from "next/link";
import { useEffect, useState } from "react";

import { CopyButton } from "@/components/copy-button";
import { ChevronRightIcon } from "@/components/icons";
import { FIELD, LABEL } from "@/components/trade-form";
import { CARD } from "@/components/ui";
import type { Irpf, IrpfAsset } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import { formatCnpj } from "@/lib/cnpj";
import { sumMoney } from "@/lib/decimal";
import { formatMoney, formatQuantity } from "@/lib/format";
import { matchesSearch } from "@/lib/positions";

import { CheckTag } from "./cost-gap-notice";

const money = (value: string, hidden: boolean) => formatMoney(value, "BRL", hidden);
/** Valor como o programa da Receita pede ("1234,56", sem separador de milhar). */
const typed = (value: string) => value.replace(".", ",");
const SHEET_LABEL: Record<string, string> = {
  isentos: "Rendimentos Isentos e Não Tributáveis",
  exclusivos: "Rendimentos Sujeitos à Tributação Exclusiva/Definitiva",
};
const anchor = (ticker: string) => `ficha-${ticker}`;
/** A partir de quantos ativos a busca aparece. */
const SEARCH_FROM = 5;
/** Abre a ficha recolhida (o link da tabela e o da tela do ativo) e a devolve. */
function openSheet(id: string): HTMLElement | null {
  const sheet = document.getElementById(id);
  sheet?.querySelector("details")?.setAttribute("open", "");
  return sheet;
}
const yearIncome = (asset: IrpfAsset) => sumMoney(asset.income.map((item) => item.amount));

/**
 * Bens e Direitos como ficha por ativo (plano 2026-12-18-ficha-irpf-por-ativo): a tabela
 * compara os ativos; cada ficha traz os campos do programa, com botão de copiar,
 * os proventos do ano nos códigos do cartão Rendimentos e o histórico de 31/12 por ano.
 */
export function AssetsCard({ data, hidden }: { data: Irpf; hidden: boolean }) {
  // O link da tela do ativo (#ficha-ITSA4) chega antes do relatório: rola quando ele aparece.
  useEffect(() => {
    const id = window.location.hash.slice(1);
    if (id.startsWith("ficha-")) openSheet(id)?.scrollIntoView({ block: "start" });
  }, [data]);
  const [search, setSearch] = useState("");
  const shown = data.assets.filter((a) => matchesSearch(search, a.ticker, a.legal_name));
  return (
    <section aria-labelledby="bens" className={CARD}>
      <div className="flex flex-col gap-1">
        <h2 id="bens" className="font-display text-lg font-semibold">
          Bens e Direitos <TermHint term="Bens e Direitos" />
        </h2>
        <p className="text-muted text-sm">
          A tabela mostra a posição dos dois anos lado a lado. Clique no ativo para abrir a ficha
          dele, com os campos que o programa pede.
        </p>
      </div>
      {data.assets.length === 0 ? (
        <p className="text-muted text-sm">
          Nenhuma ação, FII, ETF ou BDR em carteira em 31/12/{data.year - 1} ou 31/12/{data.year}.
        </p>
      ) : (
        <>
          {data.assets.length > SEARCH_FROM && (
            <label className={`${LABEL} w-full sm:w-64`}>
              Buscar ativo
              <input
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Código ou nome"
                className={FIELD}
              />
            </label>
          )}
          {shown.length === 0 ? (
            <p role="status" className="text-muted text-sm">
              Nenhum dos {data.assets.length} ativos tem esse código ou nome.
            </p>
          ) : (
            <>
              <Comparison assets={shown} year={data.year} hidden={hidden} />
              <ul className="flex flex-col gap-3">
                {shown.map((asset) => (
                  <Sheet key={asset.ticker} asset={asset} year={data.year} hidden={hidden} />
                ))}
              </ul>
            </>
          )}
        </>
      )}
      <p className="text-muted text-xs">
        Na discriminação, acrescente a corretora se quiser. Ativo comprado e vendido dentro do ano
        também entra, com as duas situações zeradas e as datas e valores na descrição; o resultado
        vai para a renda variável.
      </p>
    </section>
  );
}

function Comparison({
  assets,
  year,
  hidden,
}: {
  assets: IrpfAsset[];
  year: number;
  hidden: boolean;
}) {
  return (
    <div
      role="region"
      tabIndex={0}
      aria-label="Comparativo dos ativos"
      className="focus-visible:outline-brand relative overflow-x-auto rounded-md focus-visible:outline-2"
    >
      <table className="w-full min-w-[44rem] text-left text-sm">
        <caption className="sr-only">
          Cada ativo em 31/12/{year - 1} e 31/12/{year}, pelo custo, e os proventos de {year}
        </caption>
        <thead className="text-muted text-xs">
          <tr>
            <th scope="col" className="py-1 pr-3 font-medium">
              Ativo
            </th>
            <th scope="col" className="py-1 pr-3 font-medium">
              Código
            </th>
            <th scope="col" className="py-1 pr-3 font-medium">
              CNPJ
            </th>
            <th scope="col" className="py-1 pr-3 text-right font-medium">
              31/12/{year - 1}
            </th>
            <th scope="col" className="py-1 pr-3 text-right font-medium">
              31/12/{year}
            </th>
            <th scope="col" className="py-1 text-right font-medium">
              Proventos de {year}
            </th>
          </tr>
        </thead>
        <tbody>
          {assets.map((asset) => (
            <tr key={asset.ticker} className="border-line border-t">
              <th scope="row" className="py-1.5 pr-3 font-semibold">
                <a
                  href={`#${anchor(asset.ticker)}`}
                  onClick={() => openSheet(anchor(asset.ticker))}
                  className="text-brand underline-offset-4 hover:underline"
                >
                  {asset.ticker}
                </a>
              </th>
              <td className="py-1.5 pr-3">{asset.code ?? "Confira"}</td>
              <td className="py-1.5 pr-3 tabular-nums">
                {asset.cnpj ? formatCnpj(asset.cnpj) : <span className="text-muted">Falta</span>}
              </td>
              <td className="py-1.5 pr-3 text-right tabular-nums">
                {money(asset.cost_before, hidden)}
              </td>
              <td className="py-1.5 pr-3 text-right tabular-nums">{money(asset.cost, hidden)}</td>
              <td className="py-1.5 text-right tabular-nums">{money(yearIncome(asset), hidden)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Sheet({ asset, year, hidden }: { asset: IrpfAsset; year: number; hidden: boolean }) {
  const name = asset.legal_name;
  return (
    <li id={anchor(asset.ticker)} className="border-line scroll-mt-24 rounded-xl border">
      <details className="group">
        <summary className="focus-visible:outline-brand flex min-h-12 cursor-pointer list-none items-center gap-3 rounded-xl px-4 py-3 before:hidden! focus-visible:outline-2">
          <span className="min-w-0 flex-1">
            <span className="font-semibold">{asset.ticker}</span>{" "}
            <span className="text-muted text-sm">{CLASS_LABEL[asset.asset_class]}</span>
            {name && <span className="text-muted block text-sm">{name}</span>}
          </span>
          {(asset.estimated || asset.cost_pending) && <CheckTag />}
          <ChevronRightIcon className="text-muted size-5 shrink-0 transition-transform group-open:rotate-90 motion-reduce:transition-none" />
        </summary>
        <div className="flex flex-col gap-4 px-4 pb-4">
          <dl className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-3">
            <Field label="Grupo e código">
              {asset.code ? (
                <>
                  <span className="font-semibold">
                    Grupo {asset.code.split(".")[0]}, código {asset.code.split(".")[1]}
                  </span>{" "}
                  <span className="text-muted">{asset.code_label}</span>
                </>
              ) : (
                <span className="text-muted">Confira no programa</span>
              )}
            </Field>
            <Field label="Localização">Brasil</Field>
            <Field label="CNPJ">
              {asset.cnpj ? (
                <span className="flex items-center gap-2 tabular-nums">
                  {formatCnpj(asset.cnpj)}
                  <CopyButton text={asset.cnpj} label={`Copiar CNPJ de ${asset.ticker}`} />
                </span>
              ) : (
                <MissingRegistry what="o CNPJ" />
              )}
            </Field>
            <Field label="Negociado em bolsa">
              <span className="flex items-center gap-2">
                Sim, código {asset.ticker}
                <CopyButton
                  text={asset.ticker}
                  label={`Copiar código de negociação ${asset.ticker}`}
                />
              </span>
            </Field>
            <Situation
              label={`Situação em 31/12/${year - 1}`}
              value={asset.cost_before}
              quantity={asset.quantity_before}
              hidden={hidden}
            />
            <Situation
              label={`Situação em 31/12/${year}`}
              value={asset.cost}
              quantity={asset.quantity}
              hidden={hidden}
            />
            {asset.administrator && <Field label="Administrador">{asset.administrator}</Field>}
          </dl>
          <div className="flex flex-col gap-1">
            <p className="text-muted text-sm">Discriminação</p>
            <div className="bg-mist/60 flex items-start justify-between gap-3 rounded-xl p-3 text-sm">
              <p>{hidden ? "Descrição oculta." : asset.description}</p>
              <CopyButton
                text={asset.description}
                label={`Copiar discriminação de ${asset.ticker}`}
                hidden={hidden}
              />
            </div>
          </div>
          {asset.note && <p className="text-muted text-sm">{asset.note}</p>}
          {asset.estimated && (
            <p className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
              Há negócio deste ativo com a data de liquidação do extrato logo depois de 31/12: ele
              pode ser de um pregão do ano. Importe o Excel de Negociação para confirmar a posição.
            </p>
          )}
          {asset.cost_pending && (
            <p className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
              Falta uma compra ou o custo de uma bonificação deste ativo: a quantidade e o custo
              podem estar menores do que os reais.
            </p>
          )}
          <AssetIncome asset={asset} year={year} hidden={hidden} />
          <History asset={asset} hidden={hidden} />
        </div>
      </details>
    </li>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-muted">{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function MissingRegistry({ what }: { what: string }) {
  return (
    <span className="text-muted">
      Falta {what}:{" "}
      <Link href="/cadastro" className="text-brand underline underline-offset-4">
        preencha em Cadastro
      </Link>
    </span>
  );
}

function Situation({
  label,
  value,
  quantity,
  hidden,
}: {
  label: string;
  value: string;
  quantity: string;
  hidden: boolean;
}) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-muted">{label}</dt>
      <dd className="flex items-center gap-2 font-semibold tabular-nums">
        {money(value, hidden)}
        <CopyButton text={typed(value)} label={`Copiar ${label.toLowerCase()}`} hidden={hidden} />
      </dd>
      <dd className="text-muted text-xs">{formatQuantity(quantity, hidden)} em carteira</dd>
    </div>
  );
}

function AssetIncome({ asset, year, hidden }: { asset: IrpfAsset; year: number; hidden: boolean }) {
  if (asset.income.length === 0) {
    return (
      <p className="text-muted text-sm">
        Nenhum provento deste ativo nos códigos da declaração em {year}.
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-2 text-sm">
      <p className="font-semibold">Proventos de {year}</p>
      <ul className="flex flex-col gap-2">
        {asset.income.map((item, index) => (
          <li
            key={`${item.sheet}-${item.code}-${index}`}
            className="border-line flex flex-wrap items-center justify-between gap-2 rounded-xl border p-3"
          >
            <span>
              <span className="text-muted block text-xs">
                {item.sheet ? (SHEET_LABEL[item.sheet] ?? item.sheet) : "Confira a ficha"}
              </span>
              {item.code ? `${item.code} · ` : ""}
              {item.label ?? "Confira o código no programa"}
            </span>
            <span className="flex items-center gap-2 font-semibold tabular-nums">
              {money(item.amount, hidden)}
              <CopyButton
                text={typed(item.amount)}
                label={`Copiar valor do código ${item.code ?? ""} de ${asset.ticker}`}
                hidden={hidden}
              />
            </span>
          </li>
        ))}
      </ul>
      <p className="text-muted text-xs">
        Fonte pagadora: {asset.cnpj ? formatCnpj(asset.cnpj) : <MissingRegistry what="o CNPJ" />}
        {asset.legal_name ? `, ${asset.legal_name}` : ""}. Confira no informe de rendimentos: em
        alguns fundos o CNPJ de quem paga é outro.
      </p>
    </div>
  );
}

function History({ asset, hidden }: { asset: IrpfAsset; hidden: boolean }) {
  if (asset.history.length === 0) return null;
  const first = asset.history[0].year;
  const last = asset.history[asset.history.length - 1].year;
  return (
    <details className="text-sm">
      <summary className="focus-visible:outline-brand cursor-pointer rounded font-semibold focus-visible:outline-2">
        Histórico {first === last ? `de ${first}` : `de ${first} a ${last}`}
      </summary>
      <div
        role="region"
        tabIndex={0}
        aria-label={`Histórico de ${asset.ticker}`}
        className="focus-visible:outline-brand mt-2 overflow-x-auto rounded-md focus-visible:outline-2"
      >
        <table className="w-full min-w-[28rem] text-left text-sm">
          <caption className="sr-only">
            {asset.ticker}: quantidade e custo em 31/12 e proventos recebidos em cada ano
          </caption>
          <thead className="text-muted text-xs">
            <tr>
              <th scope="col" className="py-1 pr-3 font-medium">
                Ano
              </th>
              <th scope="col" className="py-1 pr-3 text-right font-medium">
                Quantidade em 31/12
              </th>
              <th scope="col" className="py-1 pr-3 text-right font-medium">
                Custo em 31/12
              </th>
              <th scope="col" className="py-1 text-right font-medium">
                Proventos registrados
              </th>
            </tr>
          </thead>
          <tbody>
            {asset.history.map((row) => (
              <tr key={row.year} className="border-line border-t">
                <th scope="row" className="py-1.5 pr-3 font-normal">
                  {row.year}
                </th>
                <td className="py-1.5 pr-3 text-right tabular-nums">
                  {formatQuantity(row.quantity, hidden)}
                </td>
                <td className="py-1.5 pr-3 text-right tabular-nums">{money(row.cost, hidden)}</td>
                <td className="py-1.5 text-right tabular-nums">{money(row.income, hidden)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-muted mt-1 text-xs">
        Proventos registrados: tudo o que você lançou em reais no ano, de qualquer tipo, sem os
        estimados nem a bonificação (que vai no código 18). Pode diferir dos proventos do ano acima,
        que trazem só o que vai nos códigos da declaração. O custo é o de hoje no app: avisos de
        bonificação sem custo e de liquidação depois de 31/12 aparecem no ano escolhido.
      </p>
    </details>
  );
}
