# apps/web/src/app/aluguel: aluguel de ações

Rota `/aluguel`. Dados de `/imports/lending-notes`.

| Arquivo              | Papel                                                                                                                                                         |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `page.tsx`           | Rota e título.                                                                                                                                                |
| `lending-view.tsx`   | O que segue emprestado, o rendimento por ativo nos últimos 12 meses, o rendimento por ano e os contratos das notas, com apagar um contrato ou a nota inteira. |
| `lending-upload.tsx` | Envio dos PDFs com senha; diz o que gravou e o que ficou de fora.                                                                                             |
