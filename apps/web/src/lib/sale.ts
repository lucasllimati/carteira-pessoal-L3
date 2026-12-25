/**
 * "E se eu vender?": o novo peso do ativo e o imposto da venda simulada em frases. O
 * resultado e o imposto vêm da API (`simulateSale`); aqui nenhuma alíquota ou limite.
 */
import type { SaleSimulation, SaleSimulationInput, TaxPool } from "./api";
import { percentOf, subtractMoney, toCents } from "./decimal";
import type { CurrencyCode } from "./format";
import { formatDate, formatMoney } from "./format";
import { DECIMAL_HINT, parseDecimalInput } from "./forms";

const ZERO = BigInt(0);
const isZero = (value: string) => /^0+(?:\.0*)?$/.test(value);

/** Campos digitados → corpo do pedido, ou a mensagem do que corrigir. */
export function saleInput(
  fields: { quantity: string; price: string; fees: string },
  asset: { ticker: string; currency: CurrencyCode; quantity: string },
): SaleSimulationInput | string {
  const quantity = parseDecimalInput(fields.quantity, 10);
  if (quantity === null || isZero(quantity)) {
    return `Informe uma quantidade maior que zero (${DECIMAL_HINT}).`;
  }
  if (scaled(quantity) > scaled(asset.quantity)) {
    return `Você tem ${asset.quantity.replace(".", ",")} de ${asset.ticker}: diminua a quantidade.`;
  }
  const price = parseDecimalInput(fields.price, 8);
  if (price === null || isZero(price)) {
    return `Informe o preço por unidade (${DECIMAL_HINT}).`;
  }
  const fees = fields.fees.trim() === "" ? "0" : parseDecimalInput(fields.fees, 2);
  if (fees === null) return "Custos: use um valor como 4,90 (até 2 casas).";
  return {
    ticker: asset.ticker,
    currency: asset.currency,
    quantity,
    unit_price: price,
    fees,
  };
}

/** Quantidade (até 10 casas) como inteiro, para comparar e dividir sem float. */
function scaled(quantity: string): bigint {
  const [whole, fraction = ""] = quantity.split(".");
  return BigInt(whole + fraction.padEnd(10, "0").slice(0, 10));
}

/**
 * Peso do ativo na carteira inteira da moeda depois da venda, supondo que o dinheiro saia
 * dela: o que sobra dele sobre o que sobra do total. `null` quando não sobra nada.
 */
export function weightAfterSale(
  position: { quantity: string; market_value: string | null; total_cost: string },
  quantityLeft: string,
  total: string,
): string | null {
  const value = position.market_value ?? position.total_cost;
  const held = scaled(position.quantity);
  if (held === ZERO) return null;
  const left = (toCents(value) * scaled(quantityLeft)) / held;
  const leftText = `${left / BigInt(100)}.${(left % BigInt(100)).toString().padStart(2, "0")}`;
  return percentOf(leftText, subtractMoney(total, subtractMoney(value, leftText)), 2);
}

const POOL_NAME: Record<TaxPool, string> = {
  comum: "ações, ETFs e BDRs",
  fii: "FIIs",
  day_trade: "day trade",
};

/** O imposto da venda em frases, a mais importante primeiro. */
export function saleTaxNotes(sale: SaleSimulation): string[] {
  const { tax } = sale;
  const notes: string[] = [];
  const brl = (value: string) => formatMoney(value, "BRL");
  if (tax) {
    const sold = `As vendas de ações do mês somam ${brl(tax.stock_sales_after)}`;
    const limit = `limite de ${brl(tax.stock_exemption_limit)}`;
    if (tax.loses_exemption) {
      notes.push(
        `${sold} com esta, acima do ${limit}: o lucro das que você já fez no mês deixa de ser isento.`,
      );
    } else if (tax.is_stock && !tax.stock_exempt) {
      notes.push(`${sold}, acima do ${limit}: não há isenção.`);
    } else if (tax.is_stock && tax.exempt) {
      notes.push(
        `${sold}, dentro do ${limit}: o lucro é isento${sale.day_trade ? ", menos o de day trade" : ""}. Depois dela, ainda cabem ${brl(subtractMoney(tax.stock_exemption_limit, tax.stock_sales_after))}.`,
      );
    }
    if (toCents(tax.extra_tax) < ZERO && toCents(sale.profit) < ZERO) {
      notes.push("O prejuízo desta venda diminui o imposto do mês.");
    }
    for (const { pool, change } of tax.loss_changes) {
      notes.push(
        toCents(change) > ZERO
          ? `Ficam mais ${brl(change)} de prejuízo em ${POOL_NAME[pool]} para abater de lucros futuros do mesmo grupo.`
          : `Usa ${brl(change.slice(1))} do prejuízo a compensar em ${POOL_NAME[pool]}.`,
      );
    }
    if (tax.due_date && toCents(tax.darf) > ZERO) {
      notes.push(
        `O DARF do mês, com todas as vendas, fica em ${brl(tax.darf)} e vence em ${formatDate(tax.due_date)}.`,
      );
    } else if (toCents(tax.carried_out) > ZERO) {
      notes.push(
        `O DARF do mês fica em ${brl(tax.carried_out)}, abaixo do mínimo: soma ao do mês seguinte.`,
      );
    }
    if (tax.unit_exempt) {
      notes.push("Units: a Receita não confirmou a isenção. Confira com um contador.");
    }
    if (tax.partial) {
      notes.push("O imposto da parte de day trade não está nesta conta.");
    }
    if (tax.uncertain && !sale.cost_pending) {
      notes.push(
        "O imposto pode mudar: há outra venda com o custo incompleto. Veja qual em Imposto de renda.",
      );
    }
    if (tax.estimated) {
      notes.push(
        "Estimativa: há lançamento do extrato com a data da liquidação, e o negócio pode ter sido dias antes.",
      );
    }
  }
  if (sale.tax_note) notes.push(sale.tax_note);
  if (sale.day_trade) {
    notes.push(
      "Hoje há compra e venda deste ativo (day trade). O app usa as médias do dia: confira com a nota de corretagem.",
    );
  }
  if (sale.cost_pending) {
    notes.push("O preço médio está incompleto (custo a informar): o resultado pode mudar.");
  }
  return notes;
}
