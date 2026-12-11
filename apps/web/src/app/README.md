# apps/web/src/app: rotas (App Router)

| Item | Rota | Para que serve |
| --- | --- | --- |
| `layout.tsx` | todas | Layout raiz: `<html lang="pt-BR">`, fontes baixadas no build e servidas pelo app (IBM Plex Sans para texto e tabelas, com algarismos tabulares; Bricolage Grotesque para títulos e o número do patrimônio), `PortfolioProvider` e `AppShell`. Script mínimo no `<head>` (`THEME_BOOT_SCRIPT`) aplica o tema escolhido antes da pintura; `suppressHydrationWarning` no `<html>` por causa do `data-theme`. `viewport.themeColor` pinta a barra do navegador com o fundo do tema automático (claro e escuro) e `appleWebApp` faz o app instalado no iPhone abrir sem a barra do Safari, com o nome "Carteira". |
| `globals.css` | todas | Tokens da identidade "mata e ipê" (claro e escuro): fundo, superfície, tinta, marca, painel do patrimônio com seus tons de texto e de ganho/perda, acento ipê, cor única dos gráficos (`--chart`), ganho/perda e aviso; classe `font-display`. Guia: [docs/architecture/identidade-visual.md](../../../../docs/architecture/identidade-visual.md). Temas (plano 2026-11-28): Mata claro (`:root` e `[data-theme="mata-claro"]`), automático escuro só sem `data-theme`, Mata escuro, Branco e Preto; os blocos valem em qualquer elemento com `data-theme` (amostras do seletor). Branco e Preto: interface neutra, dados em verde e âmbar (validados com a skill dataviz). `color-scheme` por tema (claro, escuro ou os dois no automático); nenhum componente usa o `dark:` do Tailwind. Fatias da distribuição: `--cat-1..7` e `--cat-other` em cada tema (claros e escuros). Na impressão (`@media print`), todos os temas usam as cores do tema claro (o fechamento do mês em PDF). |
| `not-found.tsx` | qualquer endereço inexistente | 404 em pt-BR dentro da moldura do app, com link para a visão geral. |
| `page.tsx` + `overview.tsx` | `/` | Visão geral em painel de 12 colunas: faixa do mercado (indicadores do dia, só com as cotações ligadas; desligadas, o convite fica só em "Hoje no mercado"), patrimônio, a carteira hoje e a reserva (com "cobre N meses do seu gasto médio real" quando há Finanças), o **patrimônio líquido** (`NetWorthCard`, só na carteira principal e com reserva ou contas; nas outras carteiras, um aviso), evolução de mercado × aplicado, onde está o dinheiro e, embaixo dele, "Finanças do mês" (em contas, faturas e o que sobrou; só com conta em Finanças, e também quando a carteira ainda está vazia), oportunidades, comprar para rebalancear, "Para fazer" (avisos) e proventos. Sem investimentos e com conta em Finanças (carteira principal): primeiro patrimônio líquido, evolução e Finanças do mês, e no fim um convite curto (`InvestInvite`) em vez do "Por onde você quer começar?" no topo; enquanto Finanças carrega, o convite grande não aparece. No topo, o cartão de DARF a pagar ou vencido sem pagamento (`DarfAlertCard`), quando houver, e, em janeiro, o lembrete de revisar as premissas das metas e do simulador (`AssumptionsReview`). "Finanças do mês" com erro mostra `LoadError` com "Tentar de novo" (antes sumia), e o esqueleto da reserva tem `role="status"`. |
| `carteira` | `/carteira` | Posições por moeda e vendas realizadas ([README](carteira/README.md)). |
| `metas` | `/metas` | Número mágico por ativo e metas por quantidade ou valor, em etapas ([README](metas/README.md)). |
| `familia` | `/familia` | Compartilhar uma carteira, só para ver, e ver as compartilhadas com você (ADR 0018) ([README](familia/README.md)). |
| `agenda` | `/agenda` | Vencimentos (DARF, faturas, renda fixa, aluguel) e proventos dos próximos 60 dias e o arquivo de calendário ([README](agenda/README.md)). |
| `carteiras` | `/carteiras` | Gerenciar carteiras (ADR 0009): criar, renomear, usar, tornar principal (o imposto vai junto) e apagar; a principal não pode ser apagada. |
| `analise` | `/analise` | Análise para decidir o próximo aporte: evolução, oportunidades, recomendação, rankings e lista de acompanhamento ([README](analise/README.md)). |
| `importar` | `/importar` | Envio do arquivo e opt-in de cotações ([README](importar/README.md)). |
| `proventos` | `/proventos` | Indicadores, proventos por mês, ranking com yield on cost, histórico por ano e extrato, com registro manual ([README](proventos/README.md)). |
| `renda-fixa` | `/renda-fixa` | Renda fixa, Tesouro, fundos, cripto e saldo em conta, acompanhados pelo valor: por classe, com detalhe, aportes, resgates, saldo e encerramento ([README](renda-fixa/README.md)). |
| `reserva` | `/reserva` | Reserva de emergência fora do patrimônio: valor, meta em meses de custo, rendimento por mês e onde está ([README](reserva/README.md)). |
| `lancamentos` | `/lancamentos` | Aportes por mês e extrato de compras e vendas com busca, filtros, novo, editar e excluir manuais ([README](lancamentos/README.md)). |
| `imposto` | `/imposto` | Imposto de renda: apuração mensal com DARF e o que vai para a declaração (IRPF) ([README](imposto/README.md)). |
| `financas` | `/financas` | Finanças por pessoa: resumo, lançamentos, cartões, contas, importar, orçamento, previsão e regras ([README](financas/README.md)). |
| `conta` | `/conta` | Conta e privacidade (LGPD): baixar meus dados, sair dos outros dispositivos e apagar a conta ([README](conta/README.md)). Também **trocar senha**. |
| `redefinir-senha` | `/redefinir-senha` | Página pública (fora da moldura e sem sessão) do link de redefinição de senha gerado pelo administrador ([README](redefinir-senha/README.md)). |
| `mais` | `/mais` | Menu do celular para as seções fora da barra inferior ([README](mais/README.md)). |
| `fechamento` | `/fechamento` | Fechamento do mês: investimentos, proventos, dinheiro do dia a dia e maiores gastos num lugar só, com impressão em PDF ([README](fechamento/README.md)). |
| `objetivos` | `/objetivos` | Objetivos com nome, valor e prazo ([README](objetivos/README.md)). |
| `aluguel` | `/aluguel` | Aluguel de ações pelas notas de empréstimo ([README](aluguel/README.md)). |
| `favicon.ico` | — | Ícone da aba do navegador. |
| `manifest.ts` | `/manifest.webmanifest` | Web app manifest (convenção do Next): nome "Carteira Pessoal", nome curto "Carteira", abre em `/` em tela cheia (`standalone`), `pt-BR`, cores do fundo do Mata claro (`APP_BACKGROUND` de `lib/theme.ts`) e os ícones de `public/icons` (192, 512, SVG e maskable). Sem service worker: nada fica guardado para uso offline. |
| `manifest.test.ts` | — | Testes Vitest do manifest: campos, cores iguais ao `--bg` de `globals.css` e cada ícone existente com o tamanho declarado (lê o cabeçalho do PNG), além do `apple-icon.png` de 180 px. |
| `apple-icon.png` | — | Ícone 180×180 da tela inicial do iPhone (convenção do Next: vira o `<link rel="apple-touch-icon">`); fundo cheio, o mesmo desenho de `public/icons`. |

## Direção visual

- Cores, tipografia e padrões de tela: [docs/architecture/identidade-visual.md](../../../../docs/architecture/identidade-visual.md) e os tokens de `globals.css`.
- **Navegação:** menu lateral no desktop; no celular, barra inferior (Início, Posições, "+", Proventos e Mais) e a busca "Ir para…" (Ctrl/Cmd+K) no topo.

Páginas protegidas por login exportam `instant = false`: a moldura mostra login ou "servidor indisponível" no lugar delas, e a validação de navegação instantânea do Next 16 não se aplica.

Novas rotas: crie uma pasta com `page.tsx` e o README dela, e adicione o item em `components/app-shell.tsx`.
