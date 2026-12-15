# 0024: Planilha da carteira: baixar, editar e enviar de volta

- **Status:** Aceito
- **Data:** 2026-12-15

## Contexto

Corrigir muitos lançamentos um a um na tela é lento, e quem testa quer mudar vários de uma vez. O dono pediu para exportar a carteira, editar no Excel e importar de volta, vendo o antes e o depois antes de gravar. A importação comum não serve: a chave dela vem dos campos, então "10 cotas" editado para "100" entraria como uma compra a mais.

## Decisão

- A planilha tem as colunas do modelo CSV mais `id`, o identificador do lançamento.
- **Proventos na segunda aba do Excel** (mesma data): `pagamento`, `data_com`, `ticker`, `tipo`, `valor_por_cota`, `quantidade`, `total`, `moeda` e `id`. O CSV só comporta uma tabela e leva só as compras e vendas.
  - Com `valor_por_cota`, o total é calculado pela posição na data com (ADR 0023), depois de gravar as compras e vendas do mesmo arquivo. A quantidade e o total dessa linha são só para ler; se a pessoa os mudar, a tela avisa que não valem.
  - Sem `valor_por_cota`, vale o total digitado. Provento do extrato não vira por cota.
  - O estimado não vai: ele se refaz sozinho e não se edita.
- **Aba ausente não é aba vazia:** sem a aba no arquivo, nada dela é comparado. Cada aba tem a sua opção de excluir, que some se houver duas abas iguais.
- **Duas etapas sem guardar o arquivo:** `POST /trades/sheet/preview` compara e não grava. `POST /trades/sheet` recebe o mesmo arquivo com a impressão digital (SHA-256) do que foi conferido, compara de novo sob a trava da pessoa e responde 409 se algo mudou.
- **Par de cada linha:** pelo `id`; sem ele, ou com `id` que não é desta carteira, por lançamento idêntico e depois pelo único com mesmo ativo, dia, operação e moeda. Sem par, é novo. Reenviar a mesma planilha não duplica.
- **Excluir só com pedido explícito:** o que saiu da planilha fica na carteira, a não ser que a pessoa marque a opção. A opção não existe sem a coluna `id`, sem nenhuma linha válida nem com linha com erro.
- **Editar no lugar:** corrigir um lançamento manual passa a manter o `id` (antes era substituído por outro). Sem isso, a planilha baixada perdia a validade na primeira correção.
- Uma transação e uma conferência do ledger no fim: a ordem das linhas não importa e um erro desfaz tudo.
- `POST /imports` recusa essa planilha (409 com `code: portfolio_sheet`) e a tela abre a conferência.

## Alternativas

- **Comparar só pelos campos, sem `id`:** ambíguo quando há duas compras do mesmo ativo no dia.
- **Guardar o arquivo entre as etapas:** exige tabela, prazo e limpeza de um dado pessoal.
- **Deixar mudar a quantidade do provento por cota:** ela contradiria a posição do ledger; a correção certa é na compra ou no valor por cota.
- **Gravar a planilha como uma importação:** "Desfazer" não saberia voltar as correções.

## Consequências

- Não há desfazer automático: para voltar, baixe a planilha antes de editar e envie a original.
- Lançamentos novos entram como lançados à mão.
- Eventos corporativos e renda fixa ficam fora da planilha.
