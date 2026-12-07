# apps/web/src/app/fechamento: Fechamento do mês (`/fechamento`)

Plano `docs/plans/2026-11-30-insights-and-charts.md`, fase 6. Tudo em reais, a partir do que a API já entrega: aportes por mês (`/portfolio/history`), proventos (`/income`) e a série de Finanças (`/finance/summary`). Contas em `lib/month-close.ts`.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota e título; `instant = false` porque só aparece com sessão. |
| `month-close-view.tsx` | `MonthCloseView`: abre no mês passado (o último fechado), com o seletor de mês de Finanças. **Investimentos** (compras, vendas, aporte líquido com sinal e o aplicado no fim do mês), **proventos recebidos** por ativo, **dinheiro do dia a dia** (entrou, saiu, sobrou, taxa de poupança e quanto da sobra virou aporte) e os **maiores gastos** por categoria. "Imprimir ou salvar em PDF" usa a impressão do navegador: menu, cabeçalho e barra do celular saem da folha, e o mês aparece como título. Sem Finanças no mês, explica o que falta; enquanto o mês de Finanças carrega, a seção mostra um esqueleto (a resposta de outro mês não vale) e, com erro (ex.: chave mestra trocada), mostra o erro com "Tentar de novo". Os maiores gastos esperam as categorias e saem pelo valor. O nome da carteira em uso aparece no texto e na impressão (investimentos e proventos são dela; Finanças é da pessoa). Na impressão, as cores do tema claro. Respeita "ocultar valores". Compara com o mês anterior, marca o mês em andamento, separa o provento estimado, diz o que não entra em Investimentos e só mostra "da sobra virou aporte" na carteira principal. "O que mudou desde o mês anterior": as 5 categorias com maior diferença. |
| `month-tax.tsx` | Imposto do mês escolhido: DARF, vencimento e situação, com atalho para a apuração. |
