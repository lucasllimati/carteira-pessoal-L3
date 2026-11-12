# Padrões de tela (referência: Investidor10/StatusInvest, sem copiar visual)

## Resumo / dashboard
- Linha de KPIs: patrimônio total, lucro (ganho de capital + proventos), proventos 12m, rentabilidade (12m e total vs CDI/IBOV).
- Evolução do patrimônio (barras empilhadas: aplicado vs ganho) com filtro de período e classe.
- Alocação por classe (donut com legenda e %), clicável para filtrar.

## Lista por classe de ativo
- Seção colapsável por classe (Ações, FIIs, Stocks, REITs, ETFs BR/exterior, BDRs, Tesouro, Renda Fixa, Fundos) com totais no cabeçalho: valor, variação, rentabilidade, % carteira vs % ideal.
- Colunas: ativo, quantidade, PM, preço atual, variação, rentabilidade (com proventos), saldo, % carteira, % ideal, "comprar?".
- Mobile: cada linha vira card com 3-4 campos principais e detalhe ao tocar.

## Proventos
- Média mensal 12m, total 12m, total histórico; barras mensais recebido vs a receber; matriz ano × mês; tabela com status (a receber/pago), data-com, pagamento, bruto, IR, líquido.

## IR
- Apuração mensal por categoria (vendas, resultado, prejuízo a compensar, IR devido, DARF) e IRPF anual por grupo/código com botão "copiar descrição".

## Central financeira
- Saldo por conta, fluxo do mês (entradas × saídas), gastos por categoria, orçamento vs realizado, próximas contas, faturas de cartão.

## Importação
- Upload com arrastar e soltar → pré-visualização das linhas (novas / duplicadas / com erro) → confirmar → resumo conciliado.
