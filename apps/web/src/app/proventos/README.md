# apps/web/src/app/proventos: Proventos (`/proventos`)

| Arquivo           | Para que serve                                                 |
| ----------------- | -------------------------------------------------------------- |
| `page.tsx`        | Rota e título; `instant = false` porque só aparece com sessão. |
| `income-view.tsx` | A tela de proventos, descrita abaixo.                          |

## O que a tela mostra

- **Indicadores:** últimos 12 meses (em destaque no verde), média por mês, este mês com o anterior ao lado, e total recebido.
- **Proventos por mês:** colunas de 12 meses, 24 meses ou tudo.
- **Quem mais pagou:** ranking em barras com o yield on cost (proventos de 12 meses ÷ custo atual da posição).
- **Histórico por ano:** tabela ano × mês. Rola para os lados no celular, dentro de uma região que recebe foco pelo teclado.
- **Extrato:** 15 itens por vez, com "Mostrar mais". Manuais podem ser excluídos em dois passos; importados mostram o arquivo de origem.

## Como os dados entram

- **"Registrar provento"** abre o formulário numa janela. `/proventos?novo=1` já abre aberto (atalho do "+" no celular), inclusive quando a página já estava aberta: a visão lê a URL com `useSearchParams` (por isso `page.tsx` a envolve em `Suspense`).
- O **Excel de Movimentação da B3** entra por Importar.
- A chave Reais/Dólares aparece quando há proventos nas duas moedas.
- Sem proventos, a tela explica como obter o extrato da B3 ou registrar à mão.
- Dados de `GET /income`, recarregados depois de cada mudança.
