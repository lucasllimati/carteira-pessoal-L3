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

Ideias para o dono escolher:

1. **Aviso de P/VP:** avisar quando um ativo da lista Acompanhar ficar abaixo do P/VP que você definir.
2. **Posições resumida no celular:** uma linha por ativo, com botão para voltar à lista completa. Com 55 ativos, a tela ainda tem uns 15 mil pixels.
3. **Índice na tela do ativo:** atalhos no topo para gráfico, proventos, compras e balanço, porque a tela é longa.
4. **Filtros de Oportunidades numa linha só no celular:** hoje ocupam três.

## Cuidados

- P/VP, avisos e comparações informam e terminam com "Não é recomendação de compra ou venda".
- Número de imposto só com fonte legal e vigência. Nada sai do computador sem opt-in, e só códigos.
