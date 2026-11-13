# apps/web/src/app/importar: Importar (`/importar`)

| Arquivo           | Para que serve                                                                                                                                                                                                                                                                          |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `page.tsx`        | Rota `/importar` (componente de servidor).                                                                                                                                                                                                                                              |
| `import-view.tsx` | Componente cliente: área de arrastar/escolher arquivo (.xlsx da B3 ou modelo CSV), caixa de opt-in "Buscar cotações atuais", estados carregando/erro/sucesso (com link para a visão geral e linhas ignoradas), e painéis laterais com o passo a passo da B3 e o download do modelo CSV. |

O envio usa `importFile` do `PortfolioProvider`; mudar o opt-in de cotações recalcula o último arquivo.
