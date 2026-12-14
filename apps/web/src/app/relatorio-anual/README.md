# apps/web/src/app/relatorio-anual: Relatório anual (`/relatorio-anual`)

Aba ao lado do Fechamento do mês (o menu acende "Fechamento do mês"). Plano `docs/plans/2026-12-11-padronizacao-e-historia.md`, seção 8.2. Tudo em reais, só a bolsa, a partir do que a API já entrega: série de valor (`/portfolio/value-history`), aportes por mês (`/portfolio/history`), rentabilidade (`/portfolio/returns`, só com as cotações), proventos (`/income`) e o mensal do IR (`/tax/monthly`). Contas em `lib/annual-report.ts`.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota e título; `instant = false` porque só aparece com sessão. |
| `annual-report-view.tsx` | `AnnualReportView`: seletor de ano (abre no último ano fechado), "Imprimir ou salvar em PDF" como no Fechamento e o ano numa página: valor a mercado no início e no fim com a ponte **início + dinheiro novo + resultado (preço + vendas) = fim**, o **ganho do ano** (valorização + proventos recebidos, que caem em dinheiro e não ficam no valor de mercado), a rentabilidade do ano contra o CDI (só com as cotações), compras e vendas, proventos recebidos por ativo e o DARF do ano (calculado e pago informado; sempre o da carteira principal). Ano em curso avisa que vai até hoje. Carregando, erro com "Tentar de novo" e "ocultar valores". |
