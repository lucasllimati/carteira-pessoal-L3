# Aparência (temas) e a rodada de melhorias de 28/11/2026

## Pedido

"Continue as novas implementações, inclua e melhore funcionalidades, gráficos, otimizações, review de UX/UI, de preferência o visual atual (e outros branco e preto) para eu ver como fica melhor. O que você vê que faz sentido colocar, pode fazer; pode pesquisar os concorrentes."

O dono delegou as escolhas. Este plano registra a ordem e o desenho do primeiro item.

## O que os concorrentes têm e falta aqui

Pesquisa de 28/11/2026 em páginas públicas e blogs, de cobertura rasa:

- **Kinvo:** rentabilidade contra CDI, IPCA, IFIX, Ibovespa e poupança; gráficos de alocação por tipo, setor e emissor; rebalanceamento.
- **Gorila:** consolidação e comparação com CDI, IBOV e IFIX; diagnóstico de concentração e risco por IA.
- **Investidor10:** agenda de dividendos, evolução de proventos, histórico de rentabilidade e metas financeiras.

O app já tem consolidação, proventos, IR, rebalanceamento por classe e a evolução diária. Faltam em relação a eles:

1. rentabilidade contra índices;
2. agenda de proventos a receber;
3. metas e simulador;
4. avisos.

## Ordem da rodada (um PR por item)

1. **Aparência e revisão de UX/UI** (este PR): temas Mata (o atual, claro e escuro), Branco e Preto, trocáveis na hora para comparar; revisão das telas principais nos temas.
2. **Rentabilidade contra CDI, IPCA e Ibovespa:** curva da carteira (retorno ponderado pelo tempo, sem o efeito dos aportes) contra os índices no mesmo período, mais a tabela ano × mês. Item 4 do roadmap, com ADR.
3. **Agenda de proventos:** os anúncios com data com ou pagamento por vir (a busca na B3 já os conta) num calendário "a receber", com a projeção do valor pela posição de hoje. Inclui a conferência pelo Yahoo, que estava prevista.
4. **Metas e simulador:** patrimônio-alvo e renda passiva mensal-alvo, com "quando chego lá" pelo aporte e pela rentabilidade informados.
5. **Finanças F1:** contas, OFX e categorias, pelo desenho já aprovado em `2026-11-23-finance-hub.md`.

Ficam para depois: avisos no PWA (dependem do acesso remoto), família e despesas dedutíveis.

## Item 1: temas

### Intenção

O dono quer ver o app em outras bases visuais e escolher. Por isso a troca é instantânea e fica lembrada no navegador. A identidade atual continua como padrão.

### Opções (chamadas "Aparência" em Conta)

| Tema                | Base                                   | Marca e botões | Painel do patrimônio | Dados (gráficos, ganho e perda) |
| ------------------- | -------------------------------------- | -------------- | -------------------- | ------------------------------- |
| Automático (padrão) | Mata: claro ou escuro, segue o sistema | verde-mata     | verde                | verde e âmbar                   |
| Mata claro          | `#f1f3ef`                              | verde-mata     | verde                | verde e âmbar                   |
| Mata escuro         | `#0b130f`                              | verde-claro    | verde escuro         | verde e âmbar                   |
| Branco              | branco e cinza neutro                  | preto          | preto                | verde e âmbar                   |
| Preto               | preto puro (OLED)                      | branco         | cinza quase preto    | verde e âmbar                   |

- **Princípio:** nos temas Branco e Preto a interface é neutra e só o dado tem cor. O ipê (âmbar) segue como acento do item ativo.
- **Cores dos gráficos:** validadas com o `validate_palette.js` da skill dataviz em branco (`#ffffff`) e em preto (`#0d0d0d`, `#141414`), com todas as verificações passando. Cinza puro como série foi recusado, porque lê como "sem cor".

### Como funciona

- `lib/theme.ts`:
  - `THEMES`, `readTheme`/`saveTheme`, preferência de interface no `localStorage`, sempre em `try/catch`, com valor desconhecido = automático;
  - `applyTheme` põe `data-theme` no `<html>` e `color-scheme`.
- **Sem piscar:** um script inline mínimo no `<head>` aplica o tema antes da pintura. A CSP já permite `'unsafe-inline'` nos scripts.
- `globals.css`: o automático segue `prefers-color-scheme` só quando não há `data-theme`; cada tema é um bloco de tokens. Nenhum componente muda: tudo já usa tokens.
- **Seletor:** `components/theme-picker.tsx`, um grupo de rádio com amostras do fundo, da marca e do dado, usado no cartão "Aparência" em Conta.
- **Atalho:** um botão na barra lateral percorre os temas, para comparar sem sair da tela.

### Fora do escopo

- Guardar o tema na conta, para valer em outro aparelho: não, é preferência do navegador.
- Fontes novas.

### Verificação

- Vitest de `lib/theme.ts`.
- Playwright com capturas da Visão geral, Posições, Proventos e Imposto em cada tema, mais axe (contraste) em cada um.
- Revisão de UX/UI com as skills `design:design-critique` e `design:accessibility-review` sobre as capturas; os achados são corrigidos no mesmo PR.
