# Roadmap

A lista única do que falta, na ordem de execução. Conferida em 2026-12-27. O que já saiu está em [entregas.md](entregas.md) e no `CHANGELOG.md`; o que depende do dono, nas [pendências](plans/2026-12-07-pendencias.md).

Os códigos D, T, R e O são da [revisão de 2026-12-23](plans/2026-12-23-revisao-geral.md); A, B, C e D, das [ideias de 2026-12-24](plans/2026-12-24-novas-ideias.md); F, G e T3 a T5 daqui, das [de 2026-12-26](plans/2026-12-26-novas-ideias.md). Ao entregar um item, tire a linha daqui no mesmo PR.

## P1: em andamento

1. **Finanças num lugar só:** reforma aprovada pelo dono em 2026-12-26, em seis etapas ([plano](plans/2026-12-26-financas-num-lugar-so.md)). Saíram as seis: saldo e fechamento, cobranças e falta de dinheiro, tela completa de lançamento, lista única, regras que aprendem e gráficos. Falta o dono testar com os dados dele.
2. **Open Finance:** pronto em 2026-12-27 ([ADR 0046](adr/0046-open-finance-pela-pluggy.md)). Falta o dono criar a conta grátis na Pluggy e ligar os bancos em Finanças → Bancos.
3. **Tabela e ligações:** 17 melhorias aprovadas pelo dono em 2026-12-28 ([plano](plans/2026-12-28-tabela-e-ligacoes.md)), em quatro entregas. A primeira (tabela, desfazer e teclas) saiu; faltam pessoas e cartão, ligações com o banco e o resto.

## P2: melhorias seguintes, na ordem sugerida

Da [revisão de 2026-12-27](plans/2026-12-27-revisao-geral.md), o dono escolheu todas. K1 a K12, Q1, Q2 e Q3 prontos. Q4 (TypeScript 7) espera o `typescript-eslint` aceitar.

## P3: endereço público

1. **Endereço público grátis:** autorizado pelo dono em 2026-12-26 e com comando próprio (`pnpm remote:check`, `remote:private`, `remote:public`; [roteiro](runbooks/production.md)). Falta o que só ele faz: criar a conta do Tailscale, preencher o `.env`, ter a cópia do backup e conferir no celular.

## P4: funcionalidades novas

1. **Período do IRPF 2027:** acrescentar em `domain/tax/year_calendar.py` quando a Receita divulgar (em geral, em março).
2. As ideias novas de [2026-12-26](plans/2026-12-26-novas-ideias.md), no fim da página: o dono pediu todas, e todas foram feitas.
