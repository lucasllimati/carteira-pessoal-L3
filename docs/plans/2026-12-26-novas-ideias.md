# Novas ideias (2026-12-26)

Pedido do dono em 2026-12-26: atualizar roadmap, pendências e ideias, e deixar o projeto mais completo em relatórios, informações, gastos e investimentos. As ideias de [2026-12-24](2026-12-24-novas-ideias.md) já saíram, menos A8, D1 e D3.

**Esforço:** P (até meio dia), M (um PR), G (vários PRs). Antes de começar uma linha, conferir no código se parte dela já existe.

## Entregues

- **F1:** histórico do valor patrimonial e do P/VP de cada FII, em Dados do fundo.
- **F2:** IFIX e Selic na comparação de rentabilidade.
- **F3:** rentabilidade de uma classe só, com os FIIs contra o IFIX.
- **F4:** painel dos FIIs, na aba FIIs da Análise.
- **F5:** avisos dos fundos (rendimento menor, vacância, patrimônio e informe atrasado), na aba FIIs e no Resumo da semana.
- **F6:** ganho além do CDI e da inflação, por ativo e classe, em "De onde veio o resultado".
- **F7:** "A renda cresceu de verdade?", em Proventos.
- **G1:** o Fechamento do mês já tinha tudo; agora a impressão é compacta (uma folha no uso comum).
- **G2:** "Do salário ao investimento", no Fechamento do mês.
- **G3:** gastos fixos e variáveis, em Finanças, Tendências.
- **G4:** contas que os proventos já pagam, em Proventos.
- **T1:** filtro por classe no relatório anual, no resumo da semana e na revisão do trimestre.
- **F8:** aba Ações na Análise e "Balanço da empresa" no ativo: P/L, P/VP, lucro de 12 meses e patrimônio por ação, dos balanços da CVM.
- **T2:** "Baixar planilha" em Posições, Proventos, Compras e vendas, Renda fixa, FIIs, Rentabilidade, Imposto e Relatório anual, com os filtros da tela.
- **T3:** celular com Posições mais compacta, filtros de Proventos recolhidos e Cadastro em cartões.
- **T4:** textos dos pesos em Posições.
- **T5:** Conta em abas; a primeira rentabilidade do dia caiu de uns 28 s para uns 4 s.

## Revisão de todas as telas (26/12/2026)

As 32 telas em 1366 e 390 px, com a carteira de demonstração (55 ativos). Feito:

- **Posições:** no celular cada ativo ocupa duas linhas, não três. Com "Tudo", a mesma classe em reais e em dólar repetia o identificador da caixa, e o leitor de tela lia o nome errado.
- **Número mágico e Cadastro:** 20 ativos à vista e "Mostrar mais".
- **Fechamento e Relatório anual:** os oito maiores proventos na tela; a impressão leva todos.
- **Próximos 7 dias:** DARF vencido em outro ano mostra o ano.
- **Finanças:** as médias dizem quantos meses fechados existem de verdade.
- **Acompanhar:** P/L e P/VP de cada ativo da B3, para avaliar antes de comprar.
- **Relatório anual:** a página não salta mais enquanto carrega.
- **Reserva:** a meta diz qual custo por mês ela usa, para não confundir com o gasto real.
- **Ajustes pequenos:** "Gastos" no Fechamento quando nada tem categoria; "Baixar planilha" separado dos anos no Imposto.

As quatro ideias da revisão, escolhidas pelo dono no mesmo dia, foram entregues:

1. **Aviso de P/VP:** cada ativo de Acompanhar aceita um P/VP máximo; no limite ou abaixo, aparece um aviso na Visão geral e no Resumo da semana. A lista ganhou "Editar".
2. **Posições resumida no celular:** uma linha por ativo, que abre no toque; "Completa" volta aos cartões, e a escolha fica lembrada.
3. **Atalhos no topo da tela do ativo.**
4. **Filtros de Oportunidades numa linha no celular.**

Junto com elas:

- **Gráficos com a mesma leitura:** legenda sempre à vista e um "?" que explica como ler, com a maior coluna do período. Nas séries no tempo, a dica mostra a mudança contra o período anterior; na rentabilidade, a diferença para o índice em pontos percentuais.
- **Correção importante:** a API respondia antes de gravar no banco. Quem salvava e relia em seguida podia ver o dado velho, e uma falha ao gravar aparecia como sucesso. Agora a resposta só sai depois da gravação.
- **Desempenho:** leituras iguais ao mesmo tempo viram um pedido só.
- **Acesso pelo celular:** `pnpm remote:private` e `pnpm remote:public`, com as conferências de segurança.

O dono mandou fazer tudo que não está impedido (26/12/2026). Entregues na sequência:

1. **Você há um ano**, em Patrimônio: patrimônio, proventos por mês e taxa de poupança, lado a lado.
2. **"E se pagassem mais uma?"**, em Proventos, no cartão das contas: quanto falta investir e em quanto tempo.
3. **De qual ativo é este dinheiro?**, em Proventos: acha o ativo pelo dia e pelo valor, inclusive só a parte alugada.
4. **Reembolso de ação alugada:** o extrato da B3 traz e o app lança como provento, no lugar do estimado.
5. **Avisos no celular** (ADR 0038), em Conta: DARF, fatura e, se a pessoa quiser, preço teto e P/VP, com o app fechado e sem valores.

## Mais ideias (26/12/2026; o dono pediu todas)

Feitas: H1, H2 (sem os preços no limite: a frase do topo da Visão geral já diz), H3 a H9 e H11. H8 mostra a empresa inteira, e não por ação: desdobramento e emissão tornariam os anos incomparáveis. As outras vêm em seguida.

Pedido no mesmo dia e feito junto: **histórico mês a mês dos proventos**, com filtros, média, evolução contra o ano anterior e resumo dos últimos pagamentos.

| #   | Ideia                                  | O que mostra                                                                                    | Esf. |
| --- | -------------------------------------- | ----------------------------------------------------------------------------------------------- | ---- |
| H1  | **E se a bolsa cair 30%?**             | O patrimônio com uma queda da bolsa, do dólar ou dos dois, e quantos meses de reserva sobram    | P    |
| H2  | **O que mudou desde a última visita**  | Proventos que caíram, faturas que fecharam e preços que chegaram ao limite                      | P    |
| H3  | **Aviso de entrada nova na conta**     | No celular, quando alguém entra na conta por outro aparelho                                     | P    |
| H4  | **Aviso de backup atrasado**           | No celular, quando a cópia passa de uma semana                                                  | P    |
| H5  | **Resumo do mês no celular**           | No dia 1º, um aviso que abre o Fechamento                                                       | P    |
| H6  | **Ganho do ativo e ganho do dólar**    | Em cada ativo do exterior, quanto veio do preço e quanto do câmbio, e o dólar médio das compras | M    |
| H7  | **Dois ativos lado a lado**            | P/L, P/VP, proventos, rentabilidade e peso de dois ativos na mesma tela                         | M    |
| H8  | **O lucro da empresa em 5 anos**       | Lucro e patrimônio por ação, ano a ano, dos balanços da CVM                                     | M    |
| H9  | **Vale a pena alugar?**                | Quanto o aluguel de cada ação rendeu no ano, com a taxa, e os reembolsos recebidos              | M    |
| H10 | **Por que comprei**                    | O motivo de cada compra e um lembrete para reler em seis meses                                  | M    |
| H11 | **À vista ou parcelado?**              | Qual sai mais barato, com o desconto e o rendimento do dinheiro                                 | P    |
| H12 | **Garantias e notas**                  | Foto da nota de uma compra e aviso antes de a garantia acabar                                   | M    |
| H13 | **Enviar o extrato direto do celular** | No Android, "Compartilhar" no app do banco e escolher a Carteira                                | M    |
| H14 | **Folha para a família**               | Onde está cada conta e investimento, para imprimir e guardar, sem senhas                        | M    |

## Cuidados

- P/VP, avisos e comparações informam e terminam com "Não é recomendação de compra ou venda".
- Número de imposto só com fonte legal e vigência. Nada sai do computador sem opt-in, e só códigos.
