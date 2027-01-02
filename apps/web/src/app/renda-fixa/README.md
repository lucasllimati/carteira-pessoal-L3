# apps/web/src/app/renda-fixa: Renda fixa e outros (`/renda-fixa`)

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota e título; `instant = false` porque só aparece com sessão; `Suspense` por causa do `?novo=1`. |
| `holdings-view.tsx` | A tela de investimentos acompanhados pelo valor, descrita abaixo. Os três números do topo no mesmo tamanho (o primeiro em verde, número principal da tela); grupos sem caixa alta; esqueleto com `role="status"`. No topo, a frase-resumo (`fixedIncomeStory`). |
| `fixed-overview.tsx` | "Tudo junto": caixinhas, CDB, Tesouro e o resto. Onde está (rosca e lista por tipo, banco, indexador ou prazo, que se abrem até o investimento), quanto rende (taxa ao ano e valor por mês) e os próximos 12 meses. Só em reais, com a reserva. |
| `fixed-overview.test.tsx` | As três visões, os sem taxa e valores ocultos. |
| `boxes-card.tsx` | Caixinhas e cofrinhos, por banco: valor de hoje pela taxa, quanto rendeu, atualizar saldo, ver o histórico (a mesma janela dos investimentos) e editar. O total do Nubank por taxa vira caixinha num toque ("Acompanhar como caixinha"), já com taxa e valor. |
| `boxes-card.test.tsx` | Valor, comparação com o banco e modo oculto. |
| `box-form.tsx` | Criar, editar ou aproveitar um investimento como caixinha, e atualizar o saldo separando o que entrou do que rendeu. |
| `box-split-form.tsx` | Dividir uma caixinha em várias, com nome e valor, mostrando quanto sobra. |
| `box-moves.tsx` | O que o extrato mostra de caixinha e ainda não entrou em nenhuma; a pessoa escolhe qual. |
| `box-moves.test.tsx` | Caixinhas oferecidas e modo oculto. |
| `fgc-card.tsx` | Cobertura do FGC por banco emissor, o que passa do limite, o que fica fora e o que o app não sabe classificar (`lib/fgc.ts`); com os valores ocultos, não diz quem passou nem ordena por valor. Cartão no padrão (`p-5 sm:p-6`). |
| `pension-card.tsx` | Previdência: aportes do ano, quanto do PGBL ainda abate e as alíquotas por aporte. Só aparece com um plano cadastrado. |
| `maturity-card.tsx` | "Quando o dinheiro volta": colunas por ano de vencimento, empilhadas por indexador, e o saldo por prazo (`lib/maturity-ladder.ts`). |
| `matured-card.tsx` | "Venceu": o dinheiro que caiu no extrato ao lado do investimento vencido, para encerrar com um clique (e tirar a entrada da renda); depois, para onde ele pode ir (`lib/matured.ts`). |
| `comparador/page.tsx`, `comparador/comparator-view.tsx` | "Qual rende mais depois do imposto?" (`/renda-fixa/comparador`): valor, data e até seis opções; o resultado vem do maior líquido para o menor, com o imposto, a taxa líquida e o CDB equivalente (caso rf-002). Nada é salvo; escondido com os valores ocultos. |
| `tesouro/page.tsx`, `tesouro/treasury-view.tsx`, `tesouro/rates-card.tsx` | Aba Tesouro (`/renda-fixa/tesouro`, ADR 0063): a taxa de cada título por tipo, quanto mudou e o gráfico de três anos. Teste em `tesouro/rates-card.test.tsx`. |

## O que a tela mostra

- **Por moeda:** quanto está no patrimônio (fora da reserva, em destaque), o rendimento informado e quanto está na reserva. Totais somados em centavos exatos (`lib/decimal.ts`), nunca em `number`.
- **Por classe** (Renda fixa, Tesouro Direto, Fundos, Cripto, Saldo em conta, Outros): cada investimento com nome (até duas linhas), instituição, valor atual, rendimento em R$ e % sobre o aplicado e a data do último saldo; sem saldo informado, pede para atualizar. Selo "Reserva" nos que fazem parte da reserva.
- **Encerrados:** recolhidos num bloco à parte.
- **Detalhe** (janela, `components/holding-detail.tsx`): valor atual, rendimento, o gráfico "Real × projetado" (com a taxa cadastrada), aportes e resgates, ações (atualizar saldo, aportar, resgatar, editar, encerrar, excluir), rendimento dos últimos meses com saldo e o extrato de movimentos (importados da B3 não se excluem um a um).

## Como os dados entram

- **"Novo investimento"** abre o cadastro (`components/holding-form.tsx`): nome, classe, moeda, instituição, valor de partida opcional (aplicado ou saldo de hoje) e a marca de reserva de emergência. `/renda-fixa?novo=1` já abre o formulário (atalho do "+" no celular).
- CDBs e Tesouro do **extrato de Movimentação da B3** entram por Importar, um investimento por produto.
- Dados de `GET /holdings` e `GET /holdings/{id}`; depois de cada mudança, a carteira (`/portfolio`) também é recarregada para a visão geral refletir o patrimônio.

- `redeem-card.tsx`: "De onde resgatar primeiro" (caso rf-003), com o valor de que a pessoa precisa; some com menos de dois investimentos. Testes em `redeem-card.test.tsx`.
