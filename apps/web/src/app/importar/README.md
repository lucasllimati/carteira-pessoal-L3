# apps/web/src/app/importar: Importar (`/importar`)

| Arquivo           | Para que serve                                                                                                                                                                                                                                                                          |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `page.tsx`        | Rota `/importar` (componente de servidor).                                                                                                                                                                                                                                              |
| `import-view.tsx` | Componente cliente: área de arrastar/escolher arquivo, opt-in de cotações, resultado da importação (novos, já existentes, arquivo repetido, linhas ignoradas), **histórico de importações salvas com "Desfazer"** (com confirmação) e painéis com o passo a passo da B3 e o modelo CSV. |

O envio usa `importFile` do `PortfolioProvider` (grava na conta via `POST /imports`); mudar o opt-in de cotações recarrega a carteira.
