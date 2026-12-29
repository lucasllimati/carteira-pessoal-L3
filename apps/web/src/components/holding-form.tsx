"use client";

import { useState } from "react";

import { MoneyInput, PercentInput, QuantityInput } from "@/components/number-input";
import * as api from "@/lib/api";
import type { AssetClass, CustomClass, Holding, HoldingEntryKind, HoldingInput } from "@/lib/api";
import { classKey, classNameOf, classOptions } from "@/lib/class-key";
import { holdingClasses } from "@/lib/classes";
import {
  INDEX_LABEL,
  RATE_EXAMPLE,
  type IndexKind,
  parseIndexer,
  parseTreasury,
  TAX_REGIME_LABEL,
  type TaxRegime,
  TREASURY_LABEL,
  type TreasuryBond,
} from "@/lib/fixed-income";
import { formatCnpj } from "@/lib/cnpj";
import type { CurrencyCode } from "@/lib/format";
import { PENSION_PLAN_LABEL, PENSION_REGIME_LABEL } from "@/lib/pension";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";

import { BrokerSelect } from "./broker-select";
import { NewClassFields } from "./custom-classes";
import { usePortfolio } from "./portfolio-provider";
import { FIELD, LABEL, PRIMARY } from "./trade-form";
import { BTN_LINK, BTN_SECONDARY } from "./ui";

type Values = {
  name: string;
  asset_class: AssetClass;
  /** Classe criada pela pessoa (`asset_class` é a base dela); vazio = classe fixa. */
  custom_class_id: string;
  currency: CurrencyCode;
  institution: string;
  is_emergency_reserve: boolean;
  maturity_date: string;
  rate_label: string;
  index_kind: IndexKind | "";
  index_rate: string;
  treasury_bond: TreasuryBond | "";
  treasury_quantity: string;
  tax_regime: TaxRegime | "";
  pension_plan: api.PensionPlan | "";
  pension_regime: api.PensionRegime | "";
  fund_cnpj: string;
  fund_quotas: string;
  first_kind: "deposit" | "balance";
  first_amount: string;
  first_date: string;
};

/** O fundo da cota diária (CNPJ e cotas), nulo sem os dois; texto = o que corrigir. */
function parseFund(values: Values): api.HoldingFund | string | null {
  const cnpj = values.fund_cnpj.trim();
  if (values.currency !== "BRL" || values.asset_class !== "fundos") return null;
  if (!cnpj && !values.fund_quotas.trim()) return null;
  if (cnpj.replace(/[\s./-]/g, "").length !== 14)
    return "CNPJ do fundo: são 14 caracteres. Ele está no extrato ou no informe do fundo.";
  const quotas = parseDecimalInput(values.fund_quotas, 10);
  if (quotas === null || /^0(\.0*)?$/.test(quotas))
    return "Informe quantas cotas você tem (está no extrato do fundo).";
  return { cnpj, quotas };
}

function toInput(values: Values, editing: boolean): HoldingInput | string {
  const name = values.name.trim();
  if (!name) return "Dê um nome ao investimento.";
  if (name.length > 80) return "Nome: até 80 caracteres.";
  if (values.institution.trim().length > 80) return "Instituição: até 80 caracteres.";
  const input: HoldingInput = {
    name,
    asset_class: values.asset_class,
    custom_class_id: values.custom_class_id || null,
    currency: values.currency,
    institution: values.institution.trim() || null,
    is_emergency_reserve: values.is_emergency_reserve,
    maturity_date: values.maturity_date || null,
    rate_label: values.rate_label.trim() || null,
  };
  if (values.rate_label.trim().length > 40) return "Taxa combinada: até 40 caracteres.";
  const brl = values.currency === "BRL";
  const indexer = brl ? parseIndexer(values.index_kind, values.index_rate) : null;
  if (typeof indexer === "string") return indexer;
  const treasury = brl
    ? parseTreasury(values.treasury_bond, values.treasury_quantity, values.maturity_date)
    : null;
  if (typeof treasury === "string") return treasury;
  input.indexer = indexer;
  input.treasury = treasury;
  // Tributação só para renda fixa em reais; no Tesouro vale a tabela regressiva.
  input.tax_regime =
    brl && values.asset_class === "renda_fixa" && values.tax_regime !== ""
      ? values.tax_regime
      : null;
  const pension = brl && values.asset_class === "fundos" && values.pension_plan !== "";
  input.pension_plan = pension ? values.pension_plan || null : null;
  input.pension_regime = pension ? values.pension_regime || null : null;
  const fund = parseFund(values);
  if (typeof fund === "string") return fund;
  input.fund = fund;
  if (editing || values.first_amount.trim() === "") return input;
  const amount = parseDecimalInput(values.first_amount, 2);
  if (amount === null) return `Valor inválido (${DECIMAL_HINT}).`;
  if (values.first_kind === "deposit" && /^0(\.0*)?$/.test(amount))
    return "O valor aplicado precisa ser maior que zero.";
  if (!values.first_date) return "Informe a data.";
  return {
    ...input,
    first_entry: { entry_date: values.first_date, kind: values.first_kind, amount },
  };
}

/**
 * Cadastro (ou edição) de um investimento acompanhado pelo valor: renda fixa, Tesouro,
 * fundos, cripto, saldo em conta. No cadastro, o primeiro valor é opcional.
 */
export function HoldingForm({
  holding,
  reserve = false,
  onSaved,
}: {
  holding?: Holding;
  /** Abre já marcado como reserva de emergência (atalho da página da reserva). */
  reserve?: boolean;
  onSaved: (id: string | null) => Promise<void> | void;
}) {
  const editing = holding !== undefined;
  const [values, setValues] = useState<Values>({
    name: holding?.name ?? "",
    asset_class: holding?.asset_class ?? (reserve ? "caixa" : "renda_fixa"),
    custom_class_id: holding?.custom_class?.id ?? "",
    currency: holding?.currency ?? "BRL",
    institution: holding?.institution ?? "",
    is_emergency_reserve: holding?.is_emergency_reserve ?? reserve,
    maturity_date: holding?.maturity_date ?? "",
    rate_label: holding?.rate_label ?? "",
    index_kind: holding?.indexer?.kind ?? "",
    index_rate: holding?.indexer?.rate.replace(".", ",") ?? "",
    treasury_bond: holding?.treasury?.bond ?? "",
    treasury_quantity: holding?.treasury?.quantity.replace(".", ",") ?? "",
    tax_regime: holding?.tax_regime ?? "",
    pension_plan: holding?.pension_plan ?? "",
    pension_regime: holding?.pension_regime ?? "",
    fund_cnpj: holding?.fund ? formatCnpj(holding.fund.cnpj) : "",
    fund_quotas: holding?.fund?.quotas.replace(".", ",") ?? "",
    first_kind: "deposit",
    first_amount: "",
    first_date: todayIso(),
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (key: keyof Values) => (event: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [key]: event.target.value }));
  const { data, refresh } = usePortfolio();
  const [creating, setCreating] = useState(false);
  // A recém-criada já entra na lista, antes de a carteira recarregar.
  const [added, setAdded] = useState<CustomClass[]>([]);
  const saved = data?.custom_classes ?? [];
  const classes = classOptions(
    values.currency,
    [...saved, ...added.filter((item) => !saved.some((c) => c.id === item.id))],
    holdingClasses(values.currency),
  );
  const chosenKey = values.custom_class_id || values.asset_class;

  function choose(key: string) {
    const chosen = classes.find((option) => classKey(option) === key);
    if (!chosen) return;
    setValues((current) => ({
      ...current,
      asset_class: chosen.asset_class,
      custom_class_id: chosen.custom_class?.id ?? "",
    }));
  }

  async function created(item: CustomClass) {
    setAdded((current) => [...current, item]);
    setValues((current) => ({
      ...current,
      asset_class: item.base_class,
      custom_class_id: item.id,
    }));
    setCreating(false);
    await refresh();
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const input = toInput(values, editing);
    if (typeof input === "string") {
      setError(input);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (holding) {
        await api.updateHolding(holding.id, input);
        await onSaved(holding.id);
      } else {
        const created = await api.createHolding(input);
        await onSaved(created.id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-4" noValidate>
      <div className="grid items-start gap-x-8 gap-y-4 lg:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-4">
          <label className={LABEL}>
            Nome
            <input
              value={values.name}
              onChange={set("name")}
              placeholder="CDB Banco X 110% do CDI"
              maxLength={80}
              className={FIELD}
              aria-describedby="nome-dica"
            />
            <span id="nome-dica" className="text-muted text-xs font-normal">
              Um nome que você reconheça. Não coloque número de conta.
            </span>
          </label>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className={LABEL}>
              Classe
              <select
                value={chosenKey}
                onChange={(event) => choose(event.target.value)}
                className={FIELD}
              >
                {classes.map((option) => (
                  <option key={classKey(option)} value={classKey(option)}>
                    {classNameOf(option)}
                  </option>
                ))}
              </select>
            </label>
            <label className={LABEL}>
              Moeda
              <select
                value={values.currency}
                onChange={(event) => {
                  const currency = event.target.value as CurrencyCode;
                  setValues((current) => ({
                    ...current,
                    currency,
                    asset_class: holdingClasses(currency).includes(current.asset_class)
                      ? current.asset_class
                      : "renda_fixa",
                    custom_class_id: "", // a classe criada é de uma moeda só
                  }));
                  setCreating(false);
                }}
                disabled={editing}
                className={FIELD}
              >
                <option value="BRL">Real (R$)</option>
                <option value="USD">Dólar (US$)</option>
              </select>
            </label>
            <BrokerSelect
              label="Banco ou corretora (opcional)"
              empty="Não informado"
              value={values.institution}
              onChange={(institution) => setValues((current) => ({ ...current, institution }))}
              className="sm:col-span-2"
            />
            <div className="sm:col-span-2">
              {creating ? (
                <NewClassFields
                  currency={values.currency}
                  base={values.asset_class}
                  onCreated={created}
                  onCancel={() => setCreating(false)}
                />
              ) : (
                <button type="button" onClick={() => setCreating(true)} className={BTN_LINK}>
                  Nova classe
                </button>
              )}
            </div>
          </div>
          {!editing && (
            <fieldset className="border-line grid gap-4 rounded-xl border p-4 sm:grid-cols-2">
              <legend className="px-1 text-sm font-medium">Valor de partida (opcional)</legend>
              <label className={LABEL}>
                O que é
                <select value={values.first_kind} onChange={set("first_kind")} className={FIELD}>
                  <option value="deposit">Valor que apliquei</option>
                  <option value="balance">Saldo que tenho hoje</option>
                </select>
              </label>
              <label className={LABEL}>
                Valor
                <MoneyInput
                  value={values.first_amount}
                  onChange={set("first_amount")}
                  placeholder="1.000,00"
                  className={FIELD}
                />
              </label>
              <label className={LABEL}>
                Data
                <input
                  type="date"
                  value={values.first_date}
                  onChange={set("first_date")}
                  className={FIELD}
                />
              </label>
            </fieldset>
          )}
          <label className="bg-mist flex items-start gap-3 rounded-xl p-4 text-sm">
            <input
              type="checkbox"
              checked={values.is_emergency_reserve}
              onChange={(event) =>
                setValues((current) => ({ ...current, is_emergency_reserve: event.target.checked }))
              }
              className="mt-0.5 size-4 accent-[var(--brand)]"
            />
            <span>
              <span className="font-semibold">Faz parte da reserva de emergência</span>
              <span className="text-muted mt-0.5 block">
                Fica fora do patrimônio, das metas e do plano de aporte. O rendimento aparece em
                Reserva.
              </span>
            </span>
          </label>
        </div>
        <div className="flex min-w-0 flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <label className={LABEL}>
              Vencimento (opcional)
              <input
                type="date"
                value={values.maturity_date}
                onChange={set("maturity_date")}
                className={FIELD}
              />
            </label>
            <label className={LABEL}>
              Taxa combinada (opcional)
              <input
                value={values.rate_label}
                onChange={set("rate_label")}
                placeholder="110% do CDI"
                maxLength={40}
                className={FIELD}
              />
            </label>
          </div>
          {values.currency === "BRL" && (
            <fieldset className="border-line grid gap-4 rounded-xl border p-4 sm:grid-cols-2">
              <legend className="px-1 text-sm font-medium">Projeção na curva (opcional)</legend>
              <label className={LABEL}>
                Indexador
                <select value={values.index_kind} onChange={set("index_kind")} className={FIELD}>
                  <option value="">Sem projeção</option>
                  {(Object.keys(INDEX_LABEL) as IndexKind[]).map((kind) => (
                    <option key={kind} value={kind}>
                      {INDEX_LABEL[kind]}
                    </option>
                  ))}
                </select>
              </label>
              <label className={LABEL}>
                Taxa
                <PercentInput
                  value={values.index_rate}
                  onChange={set("index_rate")}
                  placeholder={RATE_EXAMPLE[values.index_kind || "prefixed"]}
                  disabled={values.index_kind === ""}
                  className={FIELD}
                />
              </label>
              <label className={LABEL}>
                Título do Tesouro Direto
                <select
                  value={values.treasury_bond}
                  onChange={set("treasury_bond")}
                  className={FIELD}
                  aria-describedby="tesouro-dica"
                >
                  <option value="">Nenhum</option>
                  {(Object.keys(TREASURY_LABEL) as TreasuryBond[]).map((bond) => (
                    <option key={bond} value={bond}>
                      {TREASURY_LABEL[bond]}
                    </option>
                  ))}
                </select>
              </label>
              <label className={LABEL}>
                Quantidade de títulos
                <QuantityInput
                  value={values.treasury_quantity}
                  onChange={set("treasury_quantity")}
                  placeholder="2,37"
                  disabled={values.treasury_bond === ""}
                  className={FIELD}
                />
              </label>
              {values.asset_class === "renda_fixa" && (
                <label className={`${LABEL} sm:col-span-2`}>
                  Tributação (para o líquido estimado)
                  <select value={values.tax_regime} onChange={set("tax_regime")} className={FIELD}>
                    <option value="">Não informar</option>
                    {(Object.keys(TAX_REGIME_LABEL) as TaxRegime[]).map((regime) => (
                      <option key={regime} value={regime}>
                        {TAX_REGIME_LABEL[regime]}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <p id="tesouro-dica" className="text-muted text-xs sm:col-span-2">
                A projeção é uma estimativa bruta; com a tributação (no Tesouro, sempre a tabela
                regressiva), aparece também o líquido estimado. Com o título do Tesouro e as
                cotações ligadas, o valor de hoje vem do preço de resgate público (use o vencimento
                do título).
              </p>
            </fieldset>
          )}
          {values.currency === "BRL" && values.asset_class === "fundos" && (
            <fieldset className="border-line grid gap-4 rounded-xl border p-4 sm:grid-cols-2">
              <legend className="px-1 text-sm font-medium">Previdência privada (opcional)</legend>
              <label className={LABEL}>
                Plano
                <select
                  value={values.pension_plan}
                  onChange={set("pension_plan")}
                  className={FIELD}
                >
                  <option value="">Não é previdência</option>
                  {(Object.keys(PENSION_PLAN_LABEL) as api.PensionPlan[]).map((plan) => (
                    <option key={plan} value={plan}>
                      {PENSION_PLAN_LABEL[plan]}
                    </option>
                  ))}
                </select>
              </label>
              <label className={LABEL}>
                Imposto no resgate
                <select
                  value={values.pension_regime}
                  onChange={set("pension_regime")}
                  disabled={values.pension_plan === ""}
                  className={FIELD}
                >
                  <option value="">Ainda não escolhi</option>
                  {(Object.keys(PENSION_REGIME_LABEL) as api.PensionRegime[]).map((regime) => (
                    <option key={regime} value={regime}>
                      {PENSION_REGIME_LABEL[regime]}
                    </option>
                  ))}
                </select>
              </label>
              <p className="text-muted text-xs sm:col-span-2">
                Registre cada aporte com a data: é ela que conta para o limite do PGBL e para a
                alíquota.
              </p>
            </fieldset>
          )}
          {values.currency === "BRL" && values.asset_class === "fundos" && (
            <fieldset className="border-line grid gap-4 rounded-xl border p-4 sm:col-span-2 sm:grid-cols-2">
              <legend className="px-1 text-sm font-medium">Cota diária do fundo (opcional)</legend>
              <label className={LABEL}>
                CNPJ do fundo
                <input
                  value={values.fund_cnpj}
                  onChange={set("fund_cnpj")}
                  placeholder="00.000.000/0000-00"
                  maxLength={20}
                  autoComplete="off"
                  className={FIELD}
                  aria-describedby="cota-dica"
                />
              </label>
              <label className={LABEL}>
                Quantas cotas você tem
                <QuantityInput
                  value={values.fund_quotas}
                  onChange={set("fund_quotas")}
                  placeholder="1.234,567"
                  className={FIELD}
                />
              </label>
              <p id="cota-dica" className="text-muted text-xs sm:col-span-2">
                Com os dois e as cotações ligadas, o app mostra o valor de hoje pela cota que a CVM
                publica. No PGBL e no VGBL, use o CNPJ do fundo em que o plano investe. Depois de
                cada aporte ou resgate, corrija as cotas.
              </p>
            </fieldset>
          )}
        </div>
      </div>
      <p role="status" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      <button type="submit" disabled={busy} className={`${PRIMARY} self-start`}>
        {busy ? "Salvando…" : editing ? "Salvar alterações" : "Cadastrar investimento"}
      </button>
    </form>
  );
}

export const ENTRY_LABEL: Record<HoldingEntryKind, string> = {
  deposit: "Aporte",
  withdrawal: "Resgate",
  balance: "Saldo informado",
  close: "Encerramento",
};

const ENTRY_HELP: Record<HoldingEntryKind, string> = {
  deposit: "Dinheiro novo que entrou no investimento.",
  withdrawal: "Dinheiro que saiu para a sua conta.",
  balance:
    "Quanto o investimento vale nesta data (veja no app do banco). A diferença para o valor anterior é o rendimento.",
  close:
    "Resgate de tudo quando você não sabe o valor exato. Para ver o rendimento, informe também o saldo final na mesma data.",
};

/** Aporte, resgate, saldo do dia ou encerramento de um investimento. */
export function HoldingEntryForm({
  holding,
  initialKind,
  onSaved,
  onCancel,
}: {
  holding: Holding;
  initialKind: HoldingEntryKind;
  onSaved: () => Promise<void> | void;
  onCancel: () => void;
}) {
  const [kind, setKind] = useState<HoldingEntryKind>(initialKind);
  const [amount, setAmount] = useState("");
  const [date, setDate] = useState(todayIso());
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    let value = "0";
    if (kind !== "close") {
      const parsed = parseDecimalInput(amount, 2);
      if (parsed === null) {
        setError(`Valor inválido (${DECIMAL_HINT}).`);
        return;
      }
      if (kind !== "balance" && /^0(\.0*)?$/.test(parsed)) {
        setError("O valor precisa ser maior que zero.");
        return;
      }
      value = parsed;
    }
    if (!date) {
      setError("Informe a data.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.addHoldingEntry(holding.id, { entry_date: date, kind, amount: value });
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível salvar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-4" noValidate>
      <div
        role="group"
        aria-label="Tipo de movimento"
        className="bg-mist grid grid-cols-2 gap-1 rounded-2xl p-1 text-sm font-medium sm:grid-cols-4"
      >
        {(Object.keys(ENTRY_LABEL) as HoldingEntryKind[]).map((option) => (
          <button
            key={option}
            type="button"
            aria-pressed={kind === option}
            onClick={() => setKind(option)}
            className={`focus-visible:outline-brand rounded-xl px-3 py-2 focus-visible:outline-2 ${kind === option ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-ink"}`}
          >
            {option === "balance" ? "Atualizar saldo" : ENTRY_LABEL[option]}
          </button>
        ))}
      </div>
      <p className="text-muted text-sm">{ENTRY_HELP[kind]}</p>
      <div className="grid gap-4 sm:grid-cols-2">
        {kind !== "close" && (
          <label className={LABEL}>
            {kind === "balance" ? "Saldo na data" : "Valor"}
            <MoneyInput
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
              placeholder="1.000,00"
              className={FIELD}
            />
          </label>
        )}
        <label className={LABEL}>
          Data
          <input
            type="date"
            value={date}
            onChange={(event) => setDate(event.target.value)}
            className={FIELD}
          />
        </label>
      </div>
      <p role="status" className="text-loss text-sm empty:hidden">
        {error}
      </p>
      <div className="flex flex-wrap gap-3">
        <button type="submit" disabled={busy} className={PRIMARY}>
          {busy ? "Salvando…" : "Salvar"}
        </button>
        <button type="button" onClick={onCancel} className={BTN_SECONDARY}>
          Voltar
        </button>
      </div>
    </form>
  );
}
