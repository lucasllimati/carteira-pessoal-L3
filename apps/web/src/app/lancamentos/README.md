# apps/web/src/app/lancamentos: Lançamentos (`/lancamentos`)

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota e título; `instant = false` porque só aparece com sessão. |
| `entries-view.tsx` | A tela de lançamentos, descrita abaixo. |
| `flow-views.tsx` | `ByKind` (compras ou vendas de cada mês por tipo de ativo) e `YearAgainst` (este ano contra o anterior, até o mesmo dia), do cartão de compras e vendas. |
| `edit-effect.tsx` | Aviso depois de salvar: desde quando tudo foi refeito, quantos proventos acompanharam e o link para conferir os outros. |
| `broker-batch.tsx` | `BrokerBatch`: a mesma corretora em todos os lançamentos do filtro atual; por padrão só nos que estão sem nenhuma, e avisa quantos trocariam. |
| `broker-batch.test.tsx` | Testes do lote: só os sem corretora, todos sem corretora e o aviso de troca. |

## O que a tela mostra

- **Coisas para conferir:** a central de inconsistências (`IssuesCard`), com valor ou preço estranho e o botão para corrigir.
- **Compras e vendas por mês** (só a bolsa; o aporte do mês, com a renda fixa, fica em Metas e no Fechamento): 6 meses, 12 meses, 2 anos, 5 anos ou tudo (acima de dois anos, uma coluna por ano), com o "Aplicado hoje" (custo do que ainda está na carteira) e com compras (com custos) acima da linha e vendas (líquidas) abaixo, na mesma escala. A chave Reais/Dólares aparece quando há as duas moedas.
- **Extrato:** agrupado por mês, com busca por ativo e filtros de período (6 ou 12 meses, ou um ano), de tipo (compra ou venda), de origem (à mão ou importado) e de corretora (uma, ou as linhas sem nenhuma), 40 por vez com "Mostrar mais". "Definir corretora" preenche a mesma corretora em todos os do filtro. "Exportar ou editar na planilha" baixa tudo em Excel ou CSV (ADR 0024).

## Lançamentos manuais

- **"Novo lançamento"** abre o formulário numa janela. `/lancamentos?novo=1` já abre aberto (atalho do "+" no celular; com `&ativo=X`, já com o ativo, vindo do "Lançar a compra de X" da importação; com `&qtd=`, `&preco=` e `&moeda=`, a compra sugerida pelo plano de aporte, com o aviso "Compra sugerida pelo plano de aporte" para conferir antes de salvar; tudo validado por `lib/buy-link.ts`), inclusive quando a página já estava aberta: a visão lê a URL com `useSearchParams` (por isso `page.tsx` a envolve em `Suspense`).
- **"Repetir"** em cada linha e **"Repetir última compra"** ao lado de "Novo lançamento" abrem um lançamento novo com o mesmo ativo, operação, quantidade, custos e moeda, a data de hoje e o preço sugerido pelo fechamento do dia. Com os valores ocultos, o formulário repetido pede para mostrar antes, como a edição.
- Todos podem ser editados ou excluídos (exclusão em dois passos). Os importados mostram o arquivo e "(corrigido)" depois de editados; a correção vale mesmo se o arquivo for importado de novo, e a exclusão avisa que reimportar não traz de volta. Desfazer a importação apaga as linhas corrigidas.
- Erros da API (venda maior que a posição, exclusão de compra que uma venda usa) aparecem no formulário ou na linha. A venda maior que a posição pode ser gravada com "Lançar assim mesmo e corrigir depois": a central de inconsistências lembra até a compra entrar.
- **Venda em vermelho:** o lado escolhido, o aviso e o botão mudam de cor, para ninguém lançar uma venda achando que é compra.
- **Corretora:** opcional em cada lançamento; vem sozinha dos arquivos da B3. Enviar de novo um arquivo antigo preenche a corretora das linhas dele.
- Depois de cada mudança, o extrato, os aportes e a carteira são relidos.
