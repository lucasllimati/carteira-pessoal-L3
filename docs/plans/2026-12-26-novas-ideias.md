# Novas ideias (2026-12-26)

Pedido do dono em 2026-12-26: atualizar roadmap, pendências e ideias, e deixar o projeto mais completo em relatórios, informações, gastos e investimentos. As ideias de [2026-12-24](2026-12-24-novas-ideias.md) já saíram, menos A8, D1 e D3.

**Esforço:** P (até meio dia), M (um PR), G (vários PRs). Antes de começar uma linha, conferir no código se parte dela já existe.

## Em andamento

| # | O quê | Situação |
| --- | --- | --- |
| F1 | Histórico de valor patrimonial e P/VP de cada FII | API escrita na branch `feat/fii-history`; faltam os testes e a tela |
| F2 | IFIX e Selic na comparação de rentabilidade | API escrita na mesma branch; faltam os testes e os botões na tela |

## Investimentos

| # | Ideia | O que mostra | Esf. |
| --- | --- | --- | --- |
| F3 | **Seus FIIs contra o IFIX** | A rentabilidade só dos FIIs (ou de uma classe) contra o índice dela, e não a carteira toda | M |
| F4 | **Painel dos FIIs** | Todos os seus fundos lado a lado: P/VP de hoje e média histórica, rendimento de 12 meses, vacância, cotistas e segmento, com ordem por coluna | M |
| F5 | **Avisos do fundo** | Valor patrimonial caiu, vacância subiu, rendimento foi cortado ou o informe atrasou | M |
| F6 | **Ganho acima do CDI e do IPCA** | Para cada ativo e classe, quanto rendeu além do CDI e da inflação, em reais e em % | M |
| F7 | **Rendimento real da renda por FIIs e ações** | Proventos por mês descontada a inflação: a renda cresceu de verdade? | P |
| F8 | **P/L e P/VP das ações** | Lucro e patrimônio por ação dos balanços na CVM | G |

## Gastos e finanças

| # | Ideia | O que mostra | Esf. |
| --- | --- | --- | --- |
| G1 | **Relatório do mês em uma página** | Renda, gastos, sobra, aporte, proventos e patrimônio, pronto para imprimir ou salvar em PDF | M |
| G2 | **Do salário ao investimento** | Um fluxo único: quanto entrou, para onde foi e quanto virou patrimônio, no mês e no ano | M |
| G3 | **Gastos fixos e variáveis** | Quanto do mês já está comprometido antes de começar, e como isso mudou | P |
| G4 | **Custo de vida em renda passiva** | Quais contas os proventos já pagam (luz, internet, mercado), uma a uma | P |

## Relatórios e telas

| # | Ideia | O que mostra | Esf. |
| --- | --- | --- | --- |
| T1 | **Filtro por classe nos relatórios** | O mesmo filtro da Análise no relatório anual, no resumo da semana e na revisão do trimestre | M |
| T2 | **Exportar a tela** | Baixar em planilha o que cada tela mostra, com os filtros usados | M |
| T3 | **Celular** | Posições mais compacta, filtros de Proventos recolhidos e Cadastro em cartões | M |
| T4 | **Textos dos pesos** | "% na carteira" dizer que é sobre a parte daquela moeda; "Soma 100%" não aparecer com tudo vazio; "Comprar?" não repetir o aviso | P |
| T5 | **Conta em abas e rentabilidade mais rápida** | Conta dividida por assunto; a rentabilidade em menos de meio segundo | M |

## Cuidados

- P/VP, avisos e comparações informam e terminam com "Não é recomendação de compra ou venda".
- Número de imposto só com fonte legal e vigência. Nada sai do computador sem opt-in, e só códigos.
