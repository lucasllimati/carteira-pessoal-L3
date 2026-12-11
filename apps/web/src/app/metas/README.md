# apps/web/src/app/metas: Metas por ativo (`/metas`)

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota `/metas` (componente de servidor): título da página e a tela. |
| `magic-view.tsx` | Carrega `GET /portfolio/magic-number` (com cotações só se a pessoa ligou; sem elas, avisa que usa o preço médio e oferece ligar). Base do rendimento (média do ano, a padrão; último rendimento; 12 meses) com a explicação, moeda, resumo (no número mágico, quanto falta, rendimento por mês, metas), classe, ordem e marcação de vários ativos para a meta em lote. Estados de carregando, vazio e erro. Título de seção em `text-xl` (padrão visual). Padrão visual (2026-12-11): botões pelas constantes de `components/ui.ts` (mesma altura lado a lado), títulos `font-display text-lg` e cartões sem borda. |
| `asset-list.tsx` | Um ativo por linha (tabela a partir de `xl`) ou cartão: quantidade e preço usado, rendimento por cota, número mágico com barra, quanto falta em reais e cotas, meta (etapa que vale, barra e o que falta) e os botões **Definir/Ajustar meta** e **Mês a mês**. Padrão visual (2026-12-11): botões pelas constantes de `components/ui.ts` (mesma altura lado a lado), títulos `font-display text-lg` e cartões sem borda. |
| `contribution-card.tsx` | **Tenho um valor para aportar:** o que comprar para fechar o maior número de metas ou chegar ao número mágico (`lib/contribution.ts`); nada é gravado. Cartão e título no padrão (`p-5 sm:p-6`, `text-lg`). |
| `goal-form.tsx` | Meta por quantidade ou por valor, de 1 a 10 etapas, para um ou vários ativos; mostra como as etapas foram lidas e permite remover a meta. Padrão visual (2026-12-11): botões pelas constantes de `components/ui.ts` (mesma altura lado a lado), títulos `font-display text-lg` e cartões sem borda. |
| `month-detail.tsx` | Mês a mês desde janeiro: quantidade × número mágico e rendimento por cota × média do ano (dois gráficos, um eixo cada) e a tabela. |

- Contas e textos: `lib/magic.ts`. Com **ocultar valores**, números somem e as barras de progresso ficam vazias.
