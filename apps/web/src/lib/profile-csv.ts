/**
 * Planilha do cadastro dos ativos (CSV): exportar para editar no Excel ou receber
 * pronta, e importar de volta. Tudo no navegador: o arquivo nunca é enviado; o que vai
 * para a API é o JSON validado de novo lá (`PUT /assets/profiles`, tudo ou nada).
 *
 * - Colunas: codigo;setor;segmento;gestora;administrador;regiao;cnpj;razao_social (a ordem não importa;
 *   coluna ausente = campo mantido como está; célula vazia = apagar o campo).
 * - Célula que começaria com = + - @ sai com um apóstrofo na frente (o Excel não a
 *   executa como fórmula); o apóstrofo é tirado ao importar.
 * - Aceita ponto e vírgula (Excel em português) ou vírgula, aspas no padrão CSV e o
 *   BOM que o Excel põe no começo.
 */

import type { AssetProfile, AssetProfileInput } from "./api";
import { formatCnpj } from "./cnpj";

export type ProfileRow = Partial<Omit<AssetProfileInput, "ticker">> & { ticker: string };

const COLUMNS = [
  "codigo",
  "setor",
  "segmento",
  "gestora",
  "administrador",
  "regiao",
  "cnpj",
  "razao_social",
] as const;
const FIELD: Record<(typeof COLUMNS)[number], keyof ProfileRow> = {
  codigo: "ticker",
  setor: "sector",
  segmento: "segment",
  gestora: "manager",
  administrador: "administrator",
  regiao: "region",
  cnpj: "cnpj",
  razao_social: "legal_name",
};
const MAX_ROWS = 300;

/** Começo que o Excel lê como fórmula (inclui as versões de largura total). */
const FORMULA = /^[=+\-@＝＋－＠]/;

/** Neutraliza fórmula com um apóstrofo (o Excel mostra o texto) e põe aspas se precisa. */
function quote(raw: string): string {
  const value = FORMULA.test(raw) ? `'${raw}` : raw;
  return /[;"\r\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
}

export function profilesCsv(items: Omit<AssetProfile, "asset_class" | "currency">[]): string {
  const lines = [COLUMNS.join(";")];
  for (const item of items) {
    const region = item.region_auto ? "automatica" : item.region;
    lines.push(
      [
        item.ticker,
        item.sector,
        item.segment,
        item.manager,
        item.administrator,
        region,
        item.cnpj ? formatCnpj(item.cnpj) : null,
        item.legal_name,
      ]
        .map((value) => quote(value ?? ""))
        .join(";"),
    );
  }
  return lines.join("\r\n") + "\r\n";
}

/** Linhas de um CSV com aspas (RFC 4180), no separador dado. */
function rows(text: string, separator: string): string[][] {
  const out: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < text.length; i += 1) {
    const char = text[i];
    if (quoted) {
      if (char === '"' && text[i + 1] === '"') {
        cell += '"';
        i += 1;
      } else if (char === '"') {
        quoted = false;
      } else {
        cell += char;
      }
    } else if (char === '"') {
      quoted = true;
    } else if (char === separator) {
      row.push(cell);
      cell = "";
    } else if (char === "\n" || char === "\r") {
      if (char === "\r" && text[i + 1] === "\n") i += 1;
      row.push(cell);
      out.push(row);
      row = [];
      cell = "";
    } else {
      cell += char;
    }
  }
  if (cell !== "" || row.length > 0) {
    row.push(cell);
    out.push(row);
  }
  return out;
}

const normalize = (value: string) =>
  value.trim().toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");

function regionOf(raw: string): AssetProfileInput["region"] | undefined {
  const value = normalize(raw);
  if (value === "" || value === "automatica") return null;
  if (value === "nacional" || value === "internacional") return value;
  return undefined;
}

export function parseProfilesCsv(text: string): { items: ProfileRow[]; errors: string[] } {
  const clean = text.replace(/^﻿/, "");
  const firstLine = clean.split(/\r?\n/, 1)[0] ?? "";
  const separator = firstLine.includes(";") ? ";" : ",";
  const [head = [], ...body] = rows(clean, separator);
  const columns = head.map((name) => normalize(name)) as string[];
  if (!columns.includes("codigo")) {
    return { items: [], errors: ['A primeira linha precisa ter a coluna "codigo".'] };
  }
  const items: ProfileRow[] = [];
  const errors: string[] = [];
  body.forEach((cells, index) => {
    const line = index + 2;
    if (cells.every((cell) => cell.trim() === "")) return;
    const item: Record<string, unknown> = {};
    let ok = true;
    columns.forEach((column, position) => {
      if (!(column in FIELD)) return;
      const raw = (cells[position] ?? "").trim();
      const field = FIELD[column as (typeof COLUMNS)[number]];
      if (field === "region") {
        const region = regionOf(raw);
        if (region === undefined) {
          errors.push(`Linha ${line}: região deve ser nacional, internacional ou automática.`);
          ok = false;
        } else {
          item.region = region;
        }
      } else if (field === "ticker") {
        item.ticker = raw.toUpperCase();
      } else {
        // Tira o apóstrofo que a exportação pôs antes de uma fórmula (ida e volta igual).
        const text = raw.startsWith("'") && FORMULA.test(raw.slice(1)) ? raw.slice(1) : raw;
        item[field] = text === "" ? null : text;
      }
    });
    if (ok && !item.ticker) {
      errors.push(`Linha ${line}: falta o código do ativo.`);
      ok = false;
    }
    if (ok) items.push(item as ProfileRow);
  });
  if (items.length > MAX_ROWS) {
    return { items: [], errors: [`No máximo ${MAX_ROWS} ativos por planilha.`] };
  }
  return { items: errors.length > 0 ? [] : items, errors };
}
