# apps/web/src/app/aluguel: aluguel de ações

Rota `/aluguel`. Dados de `/imports/lending-notes`.

| Arquivo | Papel |
| --- | --- |
| `page.tsx` | Rota e título. |
| `lending-view.tsx` | O que segue emprestado, o rendimento por ativo nos últimos 12 meses, o rendimento por ano e os contratos das notas, com apagar um contrato ou a nota inteira. 24 px entre seções; cartão vazio com `sm:p-6`. |
| `lending-worth-card.tsx` | "Vale a pena alugar?" (`LendingWorthCard`): por ação, em 12 meses, o aluguel líquido, a parte do que a pessoa tem, a taxa e os proventos reembolsados. |
| `lending-upload.tsx` | Envio dos PDFs com senha; diz o que gravou e o que ficou de fora. Cartão no padrão (`p-5 sm:p-6`). |
