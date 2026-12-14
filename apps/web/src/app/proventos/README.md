# apps/web/src/app/proventos: Proventos (`/proventos`)

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota e título; `instant = false` porque só aparece com sessão. |
| `income-view.tsx` | A tela de proventos, descrita abaixo. O gráfico "Proventos por mês" deu lugar à análise com filtros (mesmos períodos e mais). Provento estimado aparece com o selo "estimado", a quantidade na data com e o bruto (quando há IR retido), e pode ser excluído; pagamento futuro aparece como "Previsto para". A quantidade do estimado sai formatada (ações ou cotas) e some com os valores ocultos; excluir um estimado avisa que a busca não o traz de volta. "A receber" separado do total recebido; a média explica o ÷ 12. Os números vêm primeiro; "Proventos automáticos" e "Conferir com o Yahoo" ficam no bloco recolhível "Buscar e conferir proventos", aberto só quando ainda não há provento. O texto do topo explica JCP, e o ranking explica yield on cost. Padrão visual: 4 números só a partir de `xl`, cartão "a caminho" com `sm:p-6`, esqueleto com `role="status"`. No topo, a frase-resumo (`lib/income-story.ts`): o mês contra a média de 12 meses e o que ainda vem com data marcada, sem números com "ocultar valores". |
| `outlook-card.tsx` | "O que vem pela frente": total e gráfico dos próximos 12 meses (referência, não promessa), "De onde vem o esperado" (lançado, estimado, anunciado com a data com por vir e repetição do último ano) e a agenda dos pagamentos futuros já registrados; oculto, sem valores nem gráfico. Cartão no padrão (`p-5 sm:p-6`). |
| `announced-list.tsx` | "Anunciados na B3": o que a última busca guardou e ainda não foi pago (data com, com o "?" do glossário, pagamento, valor por unidade e, antes da data com, o líquido pela quantidade de hoje); fora dos totais; oculto, sem quantidade nem valor. |
| `auto-sync.tsx` | `AutoSyncPanel`: "Buscar proventos na B3" (ADR 0011), com o aviso de que só os códigos de 4 letras saem; resumo do que entrou, do que já estava e dos códigos que falharam; sessão expirada leva ao login. O texto explica "data com" (o último dia em que era preciso ter o ativo para receber). Padrão visual (2026-12-11): botões pelas constantes de `components/ui.ts` (mesma altura lado a lado), títulos `font-display text-lg` e cartões sem borda. |
| `yahoo-check.tsx` | `YahooCheckPanel`: "Conferir com o Yahoo" (opt-in a cada clique; envia só os códigos), resumo e a lista de diferenças (faltando, sobrando, valor diferente) com data-ex, pagamento, o valor pelo Yahoo (quantidade × valor por ação) e o lançado; nada é alterado; respeita "ocultar valores"; sessão expirada leva ao login. Padrão visual (2026-12-11): botões pelas constantes de `components/ui.ts` (mesma altura lado a lado), títulos `font-display text-lg` e cartões sem borda. |
| `income-analysis.tsx` | `IncomeAnalysisCard` (**Análise com filtros**): período (12 meses, este ano, ano passado, tudo ou escolher de/até), tipo, classe e ativo numa linha acima dos gráficos; total e **média por mês do período**, quem mais pagou, o mês a mês, as participações por classe e por tipo (barra de um tom só + valores em texto) e a tabela por ativo (total, média por mês, meses com provento, % do total). Respostas antigas são descartadas ao trocar o filtro; enquanto o filtro novo carrega, os números ficam esmaecidos com `aria-busy` e um aviso. Recarrega quando os proventos mudam (`revision`), leva ao login se a sessão expirou e não deixa o início do período personalizado passar do fim; respeita "ocultar valores". O traço do gráfico mês a mês é a média móvel de 12 meses de cada mês (`rolling_average` da API), com "(N meses)" no começo do histórico; "Diferença da média" compara o mês com ela. |

## O que a tela mostra

- **Indicadores:** últimos 12 meses (em destaque no verde, com o **dividend yield** da carteira: proventos de 12 meses ÷ valor de mercado de hoje, só com as cotações de todos os ativos), média por mês, este mês com o anterior ao lado, e total recebido.
- **Proventos por mês:** colunas de 12 meses, 24 meses ou tudo.
- **Quem mais pagou:** ranking em barras com o yield on cost (proventos de 12 meses ÷ custo atual da posição).
- **Histórico por ano:** tabela ano × mês na largura toda, com o total do ano, a coluna **"Contra o ano anterior"** (▲/▼ e %; o ano de hoje contra os mesmos meses do anterior, "até mês") e o fundo de cada mês tingido pela intensidade (mapa de calor de um tom; o número continua escrito e o tom some com os valores ocultos). Rola para os lados no celular, dentro de uma região que recebe foco pelo teclado.
- **Extrato:** 15 itens por vez, com "Mostrar mais". Manuais e importados podem ser corrigidos ("Editar" abre o formulário com os valores) e excluídos em dois passos; importados mostram o arquivo de origem e "(corrigido)", e reimportar não traz de volta o excluído. Estimados só se excluem.

## Como os dados entram

- **"Registrar provento"** abre o formulário numa janela. `/proventos?novo=1` já abre aberto (atalho do "+" no celular), inclusive quando a página já estava aberta: a visão lê a URL com `useSearchParams` (por isso `page.tsx` a envolve em `Suspense`).
- O **Excel de Movimentação da B3** entra por Importar.
- A chave Reais/Dólares aparece quando há proventos nas duas moedas.
- Sem proventos, a tela explica como obter o extrato da B3 ou registrar à mão.
- Dados de `GET /income`, recarregados depois de cada mudança.
