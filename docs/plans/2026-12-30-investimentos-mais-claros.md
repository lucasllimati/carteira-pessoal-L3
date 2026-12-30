# Investimentos mais claros: menu, telas e análises (30/12/2026)

**Situação:** aprovado pelo dono em 30/12/2026, com liberdade para padronizar. Em andamento: entregas 1 e 2 feitas; a 3 é a próxima.

## Para quê

Ver a carteira com menos rolagem e menos blocos desalinhados, e responder no próprio app às perguntas que hoje levam a sites de fora: quanto cresceu, o que rende, o que está barato, o que vai cair e quando. O que já existe e funciona fica; o resto é complementado.

## Limites

- O app não recomenda compra nem venda: posição num ranking é número, não conselho. Sem "preço justo".
- Só saem códigos de ativos, com as cotações ligadas. Fontes públicas já usadas (B3, CVM, Banco Central, Yahoo).
- Empresas do exterior: preço, proventos e desempenho. Balanço (P/L, ROE, dívida) só das brasileiras, pela CVM.
- Regra fiscal nova só com fonte legal; se faltar, fica de fora e é dito na tela.
- Nenhum dado real no repositório.

## O que foi achado no código

| Queixa | Causa |
| --- | --- |
| Rentabilidade vazia | A Visão geral mostra a mesma frase para "sem dados", "deu erro" e "faltou o câmbio de algum dia" (`returns-snapshot.tsx`, `fx_missing`). Basta faltar a PTAX de um dia com dólar para a conta inteira sair vazia. Causa exata nos dados do dono: a confirmar. |
| Caixinhas fora do FGC | A soma olha só o nome (CDB, RDB, LCI...); caixinha cai em "a conferir" mesmo com o banco no cadastro (`lib/fgc.ts`). |
| Rosca de "Tudo junto" parada | Ao abrir um grupo, só a lista muda; a rosca segue com o total. Ao trocar a divisão, as cores se repetem pela posição (`fixed-overview.tsx`). |
| Oportunidades só em 30 dias | O minigráfico recebe sempre 30 dias (`month-chart.tsx`, `month_points`); o período só muda a faixa de preço. |
| Mini rolagem nas abas | A faixa de abas rola também no computador (`section-tabs.tsx`). |
| Classe x Categoria | Classe é o tipo (ação, FII, ETF), que vale para imposto e meta. Categoria é um rótulo livre. Além disso já existem classes criadas pela pessoa. |

## Abordagens

1. **Por área, seis entregas (escolha proposta).** Cada uma se testa sozinha; os defeitos saem primeiro.
2. Tudo num pacote: um só teste e uma só atualização, mas demora a aparecer e um erro segura o resto.
3. Funções novas primeiro: mais novidade cedo, sobre telas ainda desalinhadas, que seriam refeitas.

## Entregas

### 1. Consertos e menu
- Rentabilidade: dizer o motivo quando não sair; com câmbio faltando num dia, usar o último dia útil dentro do limite já aceito e, se não houver, mostrar a parte em reais com aviso.
- FGC: caixinha soma no banco do cadastro. Caixinha em RDB ou CDB conta como coberta; em fundo ou Tesouro, não; sem essa informação, uma pergunta de um toque, e até lá fica em "a conferir".
- Rosca acompanha o grupo aberto e a divisão escolhida.
- Oportunidades: 30, 60, 90 e 120 dias, 6 e 12 meses, valendo para o gráfico e para a faixa.
- Abas sem mini rolagem no computador, em todas as telas.
- Menu: lateral só com as telas de uso diário. Tema, Glossário, Lixeira, Carteiras e família, Administração, Conta e Sair vão para um menu no avatar, no topo.

### 2. Visão geral e Posições
- Topo com altura fixa em Tudo, Reais e Dólares, e a evolução como desenho sutil no fundo.
- Quatro cartões iguais: patrimônio, lucro, proventos e rentabilidade (12 meses e total). Grade única, com alturas e espaços padronizados.
- Crescimento em 1, 3, 6, 12, 24 meses e tudo, separando rentabilidade de aumento por aporte.
- O que fazer agora: filtro por tipo. Onde está o dinheiro: atual, meta e quanto passa ou falta, por classe e por ativo.
- Próximos 7 dias: cobranças da mesma pessoa somadas, com o detalhe ao abrir, e o total de todas.
- Dividend yield e yield on cost na Visão geral e na tabela de ativos.
- Posições: caixas iguais quando fechadas, com minigráfico de 12 meses; abrir pelo título inteiro; ordem só pelos seis pontinhos (com alternativa pelo teclado); reais e dólar juntos em reais, com a moeda original dentro.
- Vendas, "se eu não tivesse vendido" e direitos recolhidos numa linha cada.
- Cadastro: sem filtro de moeda, ordem alfabética, filtro por tipo. "Categoria" sai da tela; o que já foi escrito é guardado e pode virar uma classe própria.

### 3. Proventos e calendário
- O que vem pela frente (pedido de 30/12): escolher entre tudo, só o confirmado (anunciado, com data e valor) e só a projeção; em cada mês, abrir a lista dos ativos de cada parte, com valor e data.
- Primeiro o recebido, depois o que vem. Um filtro só no topo (período, tipo, ativo) para a tela toda.
- Resumo: este mês, este ano, 12 meses e total. Gráfico mensal ou anual, recebido e a receber, com subtotal por tipo.
- Tabelas com filtro e ordem pelo cabeçalho, inclusive Últimos pagamentos.
- Calendário na Agenda: data com e pagamento, recebido ou previsto, com a opção de incluir os acompanhados.

### 4. Análise e movimentações
- Desempenho geral, por tipo e por ativo; melhor e pior mês; meses positivos, negativos e neutros.
- Risco x retorno em dispersão (tamanho = valor investido) com a tabela ao lado, e volatilidade contra o Ibovespa.
- Composição por tipo, setor, segmento e ativo em rosca, barras, barra 100% ou diagrama, com a meta ao lado.
- Novo gráfico abaixo de "De onde veio o ganho" para equilibrar com a concentração: contribuição de cada tipo mês a mês.
- Compras e vendas: por mês e tipo, este ano contra o anterior, e o resumo do mês de cada ativo.

### 5. Oportunidades, acompanhados e comparação
- Oportunidades compacta, com filtro por tipo, ativo e situação (abaixo do que paguei, abaixo ou acima do teto). Rebalancear abre com a sugestão, não com a lista.
- Acompanhado se cadastra como um ativo e aparece em cinza, com preço, desempenho, proventos e yield. "Ver na minha carteira" simula o peso dele por classe e ativo, sem gravar.
- Comparar até cinco ativos, da carteira ou de fora: rentabilidade com e sem proventos e tabela de indicadores com a colocação de cada um.
- Tela do ativo: indicadores e a colocação entre os da carteira e acompanhados do mesmo tipo; tocar abre a lista completa.
- Depois, se as fontes públicas aguentarem: colocação no mercado inteiro, começando pelos FIIs.

### 6. Imposto e metas
- DARF: o ano em uma grade de 12 meses por tipo, com base, imposto, situação e pagamento, e o limite de isenção do mês.
- IRPF: resumo por ficha, com marca de "preenchida", caminho no programa da Receita, subtotal e copiar.
- Metas ligadas a patrimônio, valor num ativo, média de proventos, renda fixa e gasto por categoria, com quanto falta e data estimada pelo ritmo atual.

## Pronto quando

Cada entrega tem testes, bateria completa da API e da web, navegador a 1366 e 390 px sem rolagem lateral, `docs/telas.md` atualizado e merge só com o CI verde.
