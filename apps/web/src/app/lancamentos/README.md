# apps/web/src/app/lancamentos: Lançamentos (`/lancamentos`)

| Arquivo            | Para que serve                                                 |
| ------------------ | -------------------------------------------------------------- |
| `page.tsx`         | Rota e título; `instant = false` porque só aparece com sessão. |
| `entries-view.tsx` | A tela de lançamentos, descrita abaixo.                        |

## O que a tela mostra

- **Aportes por mês:** últimos 12 meses, com compras (com custos) acima da linha e vendas (líquidas) abaixo, na mesma escala. A chave Reais/Dólares aparece quando há as duas moedas.
- **Extrato:** agrupado por mês, com busca por ativo e filtros de tipo (compra ou venda) e de origem (à mão ou importado), 40 por vez com "Mostrar mais". "Exportar ou editar na planilha" baixa tudo em Excel ou CSV (ADR 0024).

## Lançamentos manuais

- **"Novo lançamento"** abre o formulário numa janela. `/lancamentos?novo=1` já abre aberto (atalho do "+" no celular; com `&ativo=X`, já com o ativo, vindo do "Lançar a compra de X" da importação; com `&qtd=`, `&preco=` e `&moeda=`, a compra sugerida pelo plano de aporte, com o aviso "Compra sugerida pelo plano de aporte" para conferir antes de salvar; tudo validado por `lib/buy-link.ts`), inclusive quando a página já estava aberta: a visão lê a URL com `useSearchParams` (por isso `page.tsx` a envolve em `Suspense`).
- **"Repetir"** em cada linha e **"Repetir última compra"** ao lado de "Novo lançamento" abrem um lançamento novo com o mesmo ativo, operação, quantidade, custos e moeda, a data de hoje e o preço sugerido pelo fechamento do dia. Com os valores ocultos, o formulário repetido pede para mostrar antes, como a edição.
- Todos podem ser editados ou excluídos (exclusão em dois passos). Os importados mostram o arquivo e "(corrigido)" depois de editados; a correção vale mesmo se o arquivo for importado de novo, e a exclusão avisa que reimportar não traz de volta. Desfazer a importação apaga as linhas corrigidas.
- Erros da API (venda maior que a posição, exclusão de compra que uma venda usa) aparecem no formulário ou na linha.
- Depois de cada mudança, o extrato, os aportes e a carteira são relidos.
