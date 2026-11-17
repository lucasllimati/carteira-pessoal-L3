# Identidade visual "mata e ipê"

Guia para quem cria ou altera telas da web. Os tokens ficam em `apps/web/src/app/globals.css`; as regras gerais de frontend, em `.claude/rules/frontend.md`.

## Ideia

A carteira é de uma família brasileira cuidando do próprio patrimônio. A identidade vem daí:

- **verde-mata** profundo como marca e como o painel do patrimônio;
- **amarelo-ipê** como acento, usado pouco.

O resto é quieto: fundo claro levemente esverdeado e superfícies brancas sem borda.

**Ousadia num lugar só:** o painel verde com o número do patrimônio em fonte de display. Nenhuma outra peça compete com ele.

## Paleta (claro / escuro)

| Token | Claro | Escuro | Uso |
|---|---|---|---|
| `--bg` | `#f1f3ef` | `#0b130f` | Fundo da página |
| `--surface` | `#ffffff` | `#121c17` | Cartões, tabelas, campos |
| `--ink` / `--muted` | `#0f1d16` / `#55675c` | `#e5eee8` / `#9aaea2` | Texto principal / secundário |
| `--brand` | `#0f4d3a` | `#74d3a2` | Botão principal, links, foco |
| `--panel` | `#0f4d3a` | `#123f2f` | Painel do patrimônio, login e estado vazio |
| `--on-panel-muted` | `#b5cdbf` | `#a9c6b5` | Rótulos dentro do painel |
| `--accent` | `#f2b705` | `#f5c542` | Ipê: chave de moeda selecionada, item ativo, marca |
| `--accent-ink` | `#7a5800` | `#f5c542` | Texto em tom ipê sobre fundo claro (o ipê puro não tem contraste) |
| `--chart` | `#0e7c55` | `#3aa776` | Cor única das barras de ranking e da área de evolução |
| `--series-1` / `--series-2` | `#0e7c55` / `#b07c00` | `#3aa776` / `#bf8516` | Duas séries (compras × vendas; recebido): validadas pelo script da skill `dataviz` (luminosidade, croma, daltonismo, contraste) |
| `--gain` / `--loss` | `#17784b` / `#b3261e` | `#5fcf96` / `#f0857d` | Ganho e perda, sempre com ▲▼ e texto |
| `--gain-on-panel` / `--loss-on-panel` | `#8fe3b5` / `#ffb3a7` | iguais | Ganho e perda dentro do painel verde |

Contraste conferido com o validador da skill `dataviz`. Barras e ganho/perda têm 3:1 ou mais nos dois temas; o texto segue AA.

## Tipografia

- **Bricolage Grotesque** (`font-display`): títulos de seção, o número do patrimônio e frases de destaque.
- **IBM Plex Sans:** todo o resto, com algarismos tabulares, o que alinha valores em tabelas e listas.
- Títulos em minúsculas normais, sem caixa alta nem rótulos acima dos títulos.

## Padrões

- **Painel do patrimônio:** a moeda vem de uma chave (Reais/Dólares), em vez de repetir a tela por moeda. O resultado aparece em relação ao custo.
- **Gráficos:** barras ranqueadas numa cor só, com nome, % e valor em cada linha; colunas por mês (uma série, ou duas divergentes em torno do eixo); área para evolução. Componentes em `components/charts`. Nada de arco-íris.
- **Formulários:** janela com `<dialog>` nativo (folha de baixo no celular), campos `rounded-xl`, números no padrão brasileiro e erros no próprio formulário.
- **Meta x atual:** barra da % atual com um traço fino na meta, e a diferença escrita ("acima da meta 3 p.p.").
- **Superfícies:** cartões `rounded-2xl` sem borda. Só o painel usa um raio maior (`28px`). Bordas ficam para separar linhas e para a zona de perigo.
- **Botões:** pílulas (`rounded-full`). O principal é verde-mata. Sobre o painel, o principal é ipê.
- **Celular:** tabelas largas viram cartões (Posições), sem rolagem lateral. A barra inferior marca a aba ativa com um traço ipê.
- **Títulos de página:** o cabeçalho da moldura mostra o nome da página. Quando a página repetiria o mesmo nome, o `h1` fica só para leitores de tela.

## Evitar

- Cor nova solta no código: crie ou reutilize um token.
- Ipê como texto em fundo claro, porque não tem contraste. Use `--accent-ink`.
- Cartões idênticos com sombra, gradientes decorativos e animação de entrada em cada bloco.
- Ganho ou perda só por cor.
