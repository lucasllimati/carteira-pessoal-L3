# Identidade visual "mata e ipê"

Guia para quem cria ou altera telas da web. Os tokens ficam em `apps/web/src/app/globals.css`; as regras gerais de frontend, em `.claude/rules/frontend.md`.

## Ideia

A carteira é de uma família brasileira cuidando do próprio patrimônio. A identidade vem daí:

- **verde-mata** profundo como marca e como o painel do patrimônio;
- **amarelo-ipê** como acento, usado pouco.

O resto é quieto: fundo claro levemente esverdeado e superfícies brancas sem borda.

**Ousadia num lugar só:** o painel verde com o número do patrimônio em fonte de display. Nenhuma outra peça compete com ele.

## Paleta (claro / escuro)

| Token                                 | Claro                 | Escuro                | Uso                                                                                                                             |
| ------------------------------------- | --------------------- | --------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| `--bg`                                | `#f1f3ef`             | `#0b130f`             | Fundo da página                                                                                                                 |
| `--surface`                           | `#ffffff`             | `#121c17`             | Cartões, tabelas, campos                                                                                                        |
| `--ink` / `--muted`                   | `#0f1d16` / `#55675c` | `#e5eee8` / `#9aaea2` | Texto principal / secundário                                                                                                    |
| `--brand`                             | `#0f4d3a`             | `#74d3a2`             | Botão principal, links, foco                                                                                                    |
| `--panel`                             | `#0f4d3a`             | `#123f2f`             | Painel do patrimônio, login e estado vazio                                                                                      |
| `--on-panel-muted`                    | `#b5cdbf`             | `#a9c6b5`             | Rótulos dentro do painel                                                                                                        |
| `--accent`                            | `#f2b705`             | `#f5c542`             | Ipê: chave de moeda selecionada, item ativo, marca                                                                              |
| `--accent-ink`                        | `#7a5800`             | `#f5c542`             | Texto em tom ipê sobre fundo claro (o ipê puro não tem contraste)                                                               |
| `--chart`                             | `#0e7c55`             | `#3aa776`             | Cor única das barras de ranking e da área de evolução                                                                           |
| `--series-1` / `--series-2`           | `#0e7c55` / `#b07c00` | `#3aa776` / `#bf8516` | Duas séries (compras × vendas; recebido): validadas pelo script da skill `dataviz` (luminosidade, croma, daltonismo, contraste) |
| `--gain` / `--loss`                   | `#136b43` / `#b3261e` | `#5fcf96` / `#f0857d` | Ganho e perda, sempre com ▲▼ e texto                                                                                            |
| `--gain-on-panel` / `--loss-on-panel` | `#8fe3b5` / `#ffb3a7` | iguais                | Ganho e perda dentro do painel verde                                                                                            |

Contraste conferido com o validador da skill `dataviz`. Barras e ganho/perda têm 3:1 ou mais nos dois modos; o texto segue AA.

Ganho e perda aparecem como texto de 12 px: por isso pedem **5:1 ou mais** em `--surface`, `--bg` e `--mist` de todos os temas (folga acima dos 4,5 do AA). O verde claro passou de `#17784b` (4,5 no `--mist`) para `#136b43`, o mesmo contraste do vermelho (revisão de 2026-12-14). `apps/web/src/app/tokens.test.ts` confere isso a cada mudança no `globals.css`.

## Temas (Aparência, desde 28/11/2026)

A pessoa escolhe em Conta (ou no atalho "Tema: …" da barra lateral e de Mais). A escolha fica no navegador (`lib/theme.ts`):

| Tema                     | Base                                   | Marca e painel                                                 | Dados                        |
| ------------------------ | -------------------------------------- | -------------------------------------------------------------- | ---------------------------- |
| Automático (padrão)      | Mata claro ou escuro, como o sistema   | verde-mata                                                     | verde e âmbar                |
| Mata claro / Mata escuro | a paleta acima, fixa                   | verde-mata                                                     | verde e âmbar                |
| Branco                   | `#f5f5f4` / `#ffffff`, texto `#111111` | preto (`#111111`)                                              | verde e âmbar do Mata claro  |
| Preto                    | `#000000` / `#0d0d0d`, texto `#f2f2f2` | branco na marca; painel `#1f1f1f`, um degrau acima dos cartões | verde e âmbar do Mata escuro |

- **Regra dos temas neutros:** a interface não tem cor e só o dado tem (gráficos, ganho e perda, o acento ipê do item ativo). Cinza como série de gráfico foi recusado pelo validador, porque lê como "sem cor".
- **Como criar tela:** usar só os tokens; o tema troca os valores. Nunca usar o `dark:` do Tailwind (segue o sistema, não o tema escolhido) nem hex solto.
- **`color-scheme`** (barras de rolagem, campos, seletor de data) sai do CSS pelo `data-theme`.
- **Amostras:** qualquer elemento com `data-theme` recebe os tokens daquele tema; é assim que o seletor desenha as miniaturas.

## Tipografia

- **Bricolage Grotesque** (`font-display`): títulos de seção, o número do patrimônio e frases de destaque.
- **IBM Plex Sans:** todo o resto, com algarismos tabulares, o que alinha valores em tabelas e listas.
- Títulos em minúsculas normais, sem caixa alta nem rótulos acima dos títulos.

## Padrões

- **Painel do patrimônio:** a moeda vem de uma chave (Reais/Dólares), em vez de repetir a tela por moeda. O resultado aparece em relação ao custo.
- **Gráficos:** barras ranqueadas numa cor só, com nome, % e valor em cada linha; colunas por mês (uma série, ou duas divergentes em torno do eixo); área para evolução. Componentes em `components/charts`. Nada de arco-íris.
- **Formulários:** janela com `<dialog>` nativo (folha de baixo no celular), campos `rounded-xl`, números com pontuação automática (`MoneyInput`, `PriceInput`, `QuantityInput` ou `PercentInput`, de `number-input.tsx`; nunca um `<input>` decimal solto) e erros no próprio formulário.
- **Meta x atual:** barra da % atual com um traço fino na meta, e a diferença escrita ("acima da meta 3 p.p.").
- **Superfícies:** cartões `rounded-2xl` sem borda. Só o painel usa um raio maior (`28px`). Bordas ficam para separar linhas e para a zona de perigo.
- **Botões:** pílulas (`rounded-full`). O principal é verde-mata. Sobre o painel, o principal é ipê.
- **Celular:** tabelas largas viram cartões (Posições), sem rolagem lateral. A barra inferior marca a aba ativa com um traço ipê.
- **Títulos de página:** o cabeçalho da moldura mostra o nome da página. Quando a página repetiria o mesmo nome, o `h1` fica só para leitores de tela.
- **Peças prontas:** cartão, títulos, números (três níveis), botões, ações de linha e campos estão em `apps/web/src/components/ui.ts` e `card.tsx`. Tela nova importa de lá, em vez de redefinir classes (plano `docs/plans/2026-12-11-padronizacao-e-historia.md`, seção 4).
- **Toque:** em telas de toque (`pointer: coarse`), tudo que se toca tem no mínimo 44 px de altura e os campos têm 16 px, para o iOS não dar zoom ao focar. É uma regra só, no `globals.css`. Com mouse, o tamanho é o das classes. Links dentro de texto corrido ficam do tamanho do texto, exceção que a WCAG 2.5.8 aceita.

## Evitar

- Cor nova solta no código: crie ou reutilize um token.
- Ipê como texto em fundo claro, porque não tem contraste. Use `--accent-ink`.
- Cartões idênticos com sombra, gradientes decorativos e animação de entrada em cada bloco.
- Ganho ou perda só por cor.
