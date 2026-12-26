import { describe, expect, it } from "vitest";

import { parseProfilesCsv, profilesCsv } from "./profile-csv";

const header = "codigo;setor;segmento;gestora;administrador;regiao;cnpj;razao_social;categoria";

describe("planilha do cadastro", () => {
  it("exporta com cabeçalho, ponto e vírgula e aspas quando precisa", () => {
    const csv = profilesCsv([
      {
        ticker: "HGLG11",
        sector: "Tijolo",
        segment: "Logística",
        manager: "Pátria; Investimentos",
        administrator: null,
        region: "nacional",
        region_auto: true,
        cnpj: "11222333000181",
        legal_name: "Fundo Exemplo",
        category: "Renda mensal",
      },
      {
        ticker: "ITSA4",
        sector: 'Financeiro "A"',
        segment: null,
        manager: null,
        administrator: null,
        region: "internacional",
        region_auto: false,
        cnpj: null,
        legal_name: null,
      },
    ]);

    expect(csv.split("\r\n")).toEqual([
      header,
      'HGLG11;Tijolo;Logística;"Pátria; Investimentos";;automatica;11.222.333/0001-81;Fundo Exemplo;Renda mensal',
      'ITSA4;"Financeiro ""A""";;;;internacional;;;',
      "",
    ]);
  });

  it("lê de volta o que exportou, com vírgula ou ponto e vírgula e BOM do Excel", () => {
    const text =
      "﻿codigo,setor,segmento,gestora,administrador,regiao\r\n" +
      'hglg11,Tijolo,Logística,"Pátria, Investimentos",Genial,automática\n' +
      "ITSA4,,,,,Internacional\n";

    const result = parseProfilesCsv(text);

    expect(result.errors).toEqual([]);
    expect(result.items).toEqual([
      {
        ticker: "HGLG11",
        sector: "Tijolo",
        segment: "Logística",
        manager: "Pátria, Investimentos",
        administrator: "Genial",
        region: null,
      },
      {
        ticker: "ITSA4",
        sector: null,
        segment: null,
        manager: null,
        administrator: null,
        region: "internacional",
      },
    ]);
  });

  it("colunas faltando ficam como estão (não apagam), e a ordem não importa", () => {
    const result = parseProfilesCsv("gestora;codigo\nKinea;KNRI11\n");

    expect(result.items).toEqual([{ ticker: "KNRI11", manager: "Kinea" }]);
  });

  it("aponta a linha com problema e ignora linhas em branco", () => {
    const result = parseProfilesCsv(`${header}\nHGLG11;;;;;lua\n\n;Tijolo;;;;\n`);

    expect(result.items).toEqual([]);
    expect(result.errors).toEqual([
      "Linha 2: região deve ser nacional, internacional ou automática.",
      "Linha 4: falta o código do ativo.",
    ]);
  });

  it("sem a coluna do código, nada entra", () => {
    expect(parseProfilesCsv("setor;segmento\nA;B\n").errors).toEqual([
      'A primeira linha precisa ter a coluna "codigo".',
    ]);
  });
});

describe("planilha sem fórmula", () => {
  it("célula que começa com = + - @ sai neutralizada e volta igual", () => {
    const item = {
      ticker: "HGLG11",
      sector: '=HYPERLINK("https://x";"abrir")',
      segment: "+1",
      manager: "@gestora",
      administrator: "－adm",
      region: "nacional" as const,
      region_auto: true,
      cnpj: null,
      legal_name: null,
      category: "=categoria",
    };

    const csv = profilesCsv([item]);
    const back = parseProfilesCsv(csv).items[0];

    expect(csv.split("\r\n")[1]).toBe(
      `HGLG11;"'=HYPERLINK(""https://x"";""abrir"")";'+1;'@gestora;'－adm;automatica;;;'=categoria`,
    );
    expect([back.sector, back.segment, back.manager, back.administrator, back.category]).toEqual([
      '=HYPERLINK("https://x";"abrir")',
      "+1",
      "@gestora",
      "－adm",
      "=categoria",
    ]);
  });
});
