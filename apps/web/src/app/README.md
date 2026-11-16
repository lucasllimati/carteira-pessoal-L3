# apps/web/src/app: rotas (App Router)

| Item                        | Rota         | Para que serve                                                                                                                                                                                                |
| --------------------------- | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `layout.tsx`                | todas        | Layout raiz: `<html lang="pt-BR">`, fonte IBM Plex Sans (baixada no build e servida pelo app), metadados com título por página, e os provedores `PortfolioProvider` (estado da carteira) e `AppShell` (menu). |
| `globals.css`               | todas        | Tokens de design "petróleo e latão" (claro e escuro), cores das séries de gráfico validadas pela skill dataviz, números tabulares e respeito a `prefers-reduced-motion`.                                      |
| `page.tsx` + `overview.tsx` | `/`          | Visão geral: patrimônio estimado por moeda, custo, resultado não realizado, lucro realizado, barra de alocação ("Onde está o dinheiro") e maiores variações do dia. Sem dados, convida a importar.            |
| `carteira`                  | `/carteira`  | Posições por moeda e vendas realizadas ([README](carteira/README.md)).                                                                                                                                        |
| `importar`                  | `/importar`  | Envio do arquivo e opt-in de cotações ([README](importar/README.md)).                                                                                                                                         |
| `proventos`                 | `/proventos` | Módulo planejado ([README](proventos/README.md)).                                                                                                                                                             |
| `imposto`                   | `/imposto`   | Módulo planejado ([README](imposto/README.md)).                                                                                                                                                               |
| `financas`                  | `/financas`  | Módulo planejado ([README](financas/README.md)).                                                                                                                                                              |
| `conta`                     | `/conta`     | Conta e privacidade (LGPD): baixar meus dados, sair dos outros dispositivos e apagar a conta ([README](conta/README.md)).                                                                                     |
| `mais`                      | `/mais`      | Menu do celular para as seções fora da barra inferior ([README](mais/README.md)).                                                                                                                             |
| `favicon.ico`               | —            | Ícone da aba do navegador.                                                                                                                                                                                    |

## Direção visual

- **Paleta:** tinta `#10232B`, petróleo `#0F5257` (marca, ações), névoa `#EAF1EF` (superfícies), latão (destaque do item ativo e marcadores), ganho/perda em verde/vermelho sempre com seta ou sinal. Tema escuro com degraus próprios.
- **Tipografia:** uma família (IBM Plex Sans), números tabulares; o patrimônio é o "título" da tela.
- **Navegação:** menu lateral no desktop; barra inferior com 4 abas no celular.

Páginas protegidas por login exportam `instant = false`: a moldura mostra login ou "servidor indisponível" no lugar delas, e a validação de navegação instantânea do Next 16 não se aplica.

Novas rotas: crie uma pasta com `page.tsx` e o README dela, e adicione o item em `components/app-shell.tsx`.
