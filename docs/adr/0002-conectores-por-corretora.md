# 0002. Conectores por corretora e ordem de implementação

- **Status:** Aceito
- **Data:** 2026-11-12
- **Decisores:** Lucas Lima

## Contexto

As corretoras e bancos em uso são **XP, Rico, Nubank (NuInvest + conta) e Nomad** (pendência do ADR 0001). A pessoa física não tem acesso à API da B3, e cada fonte cobre uma parte diferente: a B3 tem todas as negociações em bolsa no Brasil, mas sem taxas; as notas de corretagem trazem as taxas; o exterior (Nomad) não passa pela B3; as contas bancárias chegam por OFX.

## Decisão

Implementar os conectores nesta ordem:

| #   | Conector                                                               | Cobre                                                                                   | Observação                                                         |
| --- | ---------------------------------------------------------------------- | --------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| 1   | **Excel da Área do Investidor B3** (negociação, movimentação, posição) | Todas as corretoras BR (XP, Rico, Nubank): compras, vendas, proventos, eventos, Tesouro | Base do MVP. Não traz corretagem/emolumentos                       |
| 2   | **Template próprio CSV/XLSX** (BR e exterior)                          | Nomad e qualquer fonte sem conector, mais ajustes manuais                               | Garante cobertura total desde o MVP                                |
| 3   | **OFX**                                                                | Conta Nubank e demais bancos (central financeira)                                       | Padrão aberto; parser com `defusedxml`                             |
| 4   | **Nota de corretagem SINACOR (PDF)**                                   | XP e Rico (mesmo grupo e layout), Nubank/NuInvest (layout a confirmar)                  | Enriquece os lançamentos da B3 com taxas exatas para o preço médio |
| 5   | **Extrato da Nomad**                                                   | Operações e dividendos no exterior com impostos retidos                                 | Formato a definir com amostra real; até lá, template               |
| 6   | **Pluggy / Open Finance** (opt-in)                                     | Sincronização automática de contas e investimentos                                      | Fase 3, depois de validar os termos de uso pessoal                 |

Regras comuns: idempotência por `dedupe_key`, fixtures só anonimizadas, um README por conector (skill `new-connector`).

## Alternativas consideradas

| Alternativa                       | Por que não                                                                                           |
| --------------------------------- | ----------------------------------------------------------------------------------------------------- |
| Começar pelas notas de corretagem | Cobrem só parte do histórico e exigem um parser por layout; a B3 cobre todas as corretoras de uma vez |
| Só Pluggy                         | Depende de terceiro e do escopo de dados de investimento disponível; fica como opcional               |
| Scraping das corretoras           | Viola termos de uso, é frágil e exigiria guardar credenciais                                          |

## Consequências

- **Positivas:** MVP cobre todas as corretoras BR com um conector; exterior coberto pelo template desde o início.
- **Negativas / custos:** até existir o parser de notas, o preço médio da B3 fica sem taxas (o usuário pode lançá-las pelo template); o layout de Nubank e Nomad depende de amostras reais.
- **Revisar quando:** chegar a amostra das notas Nubank e do extrato Nomad, ou entrar uma corretora nova.

## Pendências

- Exportar e anonimizar uma amostra de cada formato (B3, nota XP/Rico, nota Nubank, extrato Nomad, OFX Nubank) para virar golden file.
