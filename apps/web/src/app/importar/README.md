# apps/web/src/app/importar: Importar (`/importar`)

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota `/importar` (componente de servidor). |
| `import-view.tsx` | Envio do arquivo (arrastar ou escolher): modelo CSV, Excel de **Negociação** (compras e vendas) ou de **Movimentação** da B3 (proventos), reconhecidos pelo conteúdo. O resultado diz quantos lançamentos ou proventos entraram e leva à visão geral ou a Proventos. Opt-in de cotações, histórico de importações com o tipo de cada arquivo e "Desfazer" (os proventos da importação saem juntos; a confirmação avisa que ativos que saírem da carteira perdem o preço teto e as metas), e a ajuda de como obter cada arquivo. Com mais de uma carteira, diz para qual carteira vai a importação e avisa quando não é a principal (não conta no imposto). O passo a passo da B3 tem link para a Área do Investidor (abre em outra aba) e explica desdobramento, bonificação, corretagem e subscrição em poucas palavras; o "Desfazer" pergunta em quatro frases curtas. |
| `note-import.tsx` | Notas de corretagem (PDF): vários arquivos de uma vez, prévia, escolha dos lançamentos, aplicar e desfazer. |

A nota de corretagem em PDF tem seção própria (`note-import.tsx`): um ou vários arquivos (até 30, 2 MB cada e 10 MB juntos) e uma senha para todos; a prévia resume o que casou, diz de cada nota se o IRRF impresso saiu do líquido (e vale na tela Imposto) ou se a estimativa continua, lista os arquivos que não abriram e mostra a taxa de cada linha e o lançamento que a recebe (a pessoa escolhe nos casos ambíguos; com quatro notas ou mais, as sem pendência vêm fechadas); aplicar grava com os arquivos que foram lidos e, na lista de notas aplicadas (as 8 últimas e "Mostrar todas"), há "Desfazer". Os PDFs e a senha ficam só na tela até aplicar; a seção recomeça ao trocar de carteira.

O envio usa `importFile` do `PortfolioProvider` (grava na conta via `POST /imports`); mudar o opt-in de cotações recarrega a carteira.
