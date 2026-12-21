# Renda variável no Brasil

Validado em 20/11/2026 nas fontes oficiais. `confirmado` = conferido; `aberta` = ver `docs/fiscal/duvidas.md`. Implementado em `apps/api/src/carteira/domain/tax/` (regras versionadas em `rules.py`).

| Categoria | Alíquota | Isenção | IRRF | Compensação | Fonte | Status |
| --- | --- | --- | --- | --- | --- | --- |
| Ações, operações comuns | 15% | Alienações de ações no mês ≤ R$ 20.000 (só ações; ouro tem limite próprio) | 0,005% da alienação | Com qualquer operação comum (à vista, opções, futuro, termo) | Lei 11.033/2004, arts. 2º, II e 3º, I; IN RFB 1.585/2015, arts. 57, 59, 63 e 64; Perguntão 2026, perguntas 706, 707 e 709 | confirmado |
| Day trade | 20% | Nenhuma | 1% do resultado positivo do dia (perdas do mesmo dia compensam; sem dispensa de R$ 1); abate o imposto do mês e dos meses seguintes até dezembro | Só com day trade | Lei 11.033/2004, art. 2º, I; Lei 9.959/2000, art. 8º; IN RFB 1.585/2015, art. 65; Perguntão 2026, perguntas 705, 706, 709 e 712 a 715 (conferido em 08/12/2026) | confirmado (casamento pela ordem e mesma corretora: dúvida 5; FII: dúvida 26) |
| FII / Fiagro | 20% | Nenhuma | 0,005% da alienação | Só com FII/Fiagro | Lei 8.668/1993, arts. 18 e 20-D; IN RFB 1.585/2015, arts. 37 e 63 | confirmado (Fiagro: compensação parcial, dúvida 13) |
| ETF de renda variável | 15% | Nenhuma (não entra no limite) | 0,005% | Com operações comuns | IN RFB 1.585/2015, arts. 27, 56 e 59, § 2º | confirmado |
| BDR | 15% | Nenhuma | 0,005% | Com operações comuns | Solução de Consulta Cosit 39/2022 | confirmado |
| ETF de renda fixa | Tabela própria | n/a | Na fonte | n/a | Lei 13.043/2014 | dúvida 14 |
| Units | como ações? | ? | 0,005% | operações comuns | sem manifestação da RFB | dúvida 7 |

## Mecânica (confirmada)

- Despesas efetivamente pagas destacadas na nota (corretagem, emolumentos etc.) entram no custo de compra e saem do valor de venda; rateio por valor com várias operações no dia (Perguntão 2026, pergunta 708; IN, art. 56, §§ 3º e 4º).
- Preço médio ponderado por ativo, somando todas as corretoras.
- Apuração mensal; o prejuízo carrega sem prazo e não volta para meses anteriores (perguntas 710 e 711). O programa **não** traz o prejuízo do ano anterior para janeiro: informe no Demonstrativo.
- Prejuízo em mês isento é compensável, desde que informado no Demonstrativo (IN, art. 59, § 1º; pergunta 729).
- O limite de R$ 20 mil usa a data do pregão (pergunta 745) e vale por pessoa (IN, art. 59, § 3º).
- IRRF de 0,005%: dispensado quando a soma do imposto do mês é ≤ R$ 1,00 (Lei 11.033, art. 2º, §§ 4º e 5º). Abate o imposto do mês e, se sobrar, o dos meses seguintes até dezembro; o saldo vai para a declaração (art. 2º, § 7º; Ajuda do IRPF 2026). Venda com nota aplicada usa o IRRF que a nota mostra como descontado (casos irrf-006 e irrf-007); as demais são estimadas.
- Eventos: desdobramento e grupamento ajustam quantidade e PM sem mudar o custo total; bonificação entra pelo custo atribuído pela companhia (Lei 9.249/1995, art. 10, § 1º). Leilão de frações: dúvida 6.

- Direitos de subscrição (de ações e de cotas de FII) vendidos em bolsa: 15% sobre o ganho, nas operações comuns, fora das isenções e do limite de R$ 20 mil das ações (Solução de Consulta Cosit 166/2021; caso direitos-001). IRRF de 0,005% como as demais alienações em bolsa (IN 1.585, art. 63). **Status: confirmado** (ementa). Custo (zero do direito recebido, o preço do comprado, médio por código) e custos da venda fora do resultado: decisões do app, sem fonte (caso direitos-001). Recibos de subscrição: sem fonte (dúvida 32).

## Mudanças recentes

- MP 1.303/2025 (alíquota única de 17,5%): perdeu a vigência em 8/10/2025 sem virar lei.
- Lei 15.270/2025: não muda alíquotas nem a isenção; cria IRRF de 10% sobre dividendos acima de R$ 50 mil/mês e o IRPFM (dúvida 2).
- LC 224/2025: IRRF de JCP de 17,5% desde 1º/1/2026.

## Fontes

- Lei 11.033/2004: <https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm>
- Lei 8.668/1993: <https://www.planalto.gov.br/ccivil_03/leis/l8668.htm>
- IN RFB 1.585/2015: <https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494>
- Perguntão IRPF 2026: <https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf>
- Solução de Consulta Cosit 39/2022: <https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=126441>
- Solução de Consulta Cosit 166/2021 (DOU de 29/09/2021): <https://normas.receita.fazenda.gov.br/sijut2consulta/consulta.action?termoBusca=Solu%C3%A7%C3%A3o+de+Consulta+Cosit+166+2021>
