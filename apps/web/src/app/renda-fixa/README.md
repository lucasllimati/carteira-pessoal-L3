# apps/web/src/app/renda-fixa: Renda fixa e outros (`/renda-fixa`)

| Arquivo             | Para que serve                                                                                                                                                                                  |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `page.tsx`          | Rota e título; `instant = false` porque só aparece com sessão; `Suspense` por causa do `?novo=1`.                                                                                               |
| `holdings-view.tsx` | A tela de investimentos acompanhados pelo valor, descrita abaixo.                                                                                                                               |
| `fgc-card.tsx`      | Cobertura do FGC por banco emissor, o que passa do limite, o que fica fora e o que o app não sabe classificar (`lib/fgc.ts`); com os valores ocultos, não diz quem passou nem ordena por valor. |
| `maturity-card.tsx` | "Quando o dinheiro volta": saldo por prazo de vencimento (`lib/maturity-ladder.ts`).                                                                                                            |

## O que a tela mostra

- **Por moeda:** quanto está no patrimônio (fora da reserva, em destaque), o rendimento informado e quanto está na reserva. Totais somados em centavos exatos (`lib/decimal.ts`), nunca em `number`.
- **Por classe** (Renda fixa, Tesouro Direto, Fundos, Cripto, Saldo em conta, Outros): cada investimento com nome (até duas linhas), instituição, valor atual, rendimento em R$ e % sobre o aplicado e a data do último saldo; sem saldo informado, pede para atualizar. Selo "Reserva" nos que fazem parte da reserva.
- **Encerrados:** recolhidos num bloco à parte.
- **Detalhe** (janela, `components/holding-detail.tsx`): valor atual, rendimento, aportes e resgates, ações (atualizar saldo, aportar, resgatar, editar, encerrar, excluir), rendimento dos últimos meses com saldo e o extrato de movimentos (importados da B3 não se excluem um a um).

## Como os dados entram

- **"Novo investimento"** abre o cadastro (`components/holding-form.tsx`): nome, classe, moeda, instituição, valor de partida opcional (aplicado ou saldo de hoje) e a marca de reserva de emergência. `/renda-fixa?novo=1` já abre o formulário (atalho do "+" no celular).
- CDBs e Tesouro do **extrato de Movimentação da B3** entram por Importar, um investimento por produto.
- Dados de `GET /holdings` e `GET /holdings/{id}`; depois de cada mudança, a carteira (`/portfolio`) também é recarregada para a visão geral refletir o patrimônio.
