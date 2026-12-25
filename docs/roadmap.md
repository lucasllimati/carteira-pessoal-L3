# Roadmap

A lista única do que falta, na ordem de execução. Conferida em 2026-12-25. O que já saiu está em [entregas.md](entregas.md) e no `CHANGELOG.md`; o que depende do dono, nas [pendências](plans/2026-12-07-pendencias.md).

Os códigos D, T, R e O são da [revisão de 2026-12-23](plans/2026-12-23-revisao-geral.md); A, B e C, das [novas ideias](plans/2026-12-24-novas-ideias.md). Ao entregar um item, tire a linha daqui no mesmo PR.

## P0: segurança antes de abrir na internet

| Item | O que muda |
| --- | --- |
| 2FA obrigatório | Fora do uso local, a conta só abre os dados depois de ligar a verificação em duas etapas |
| R5 Papel do banco | A API deixa de usar o superusuário; migração e execução com papéis separados |
| R7 Contêiner | Imagem por digest, `no-new-privileges`, `cap_drop`, limite de memória e `HEALTHCHECK` |
| R13 Registros | Arquivo com rotação e aviso de falhas de login em sequência |
| C1 Perdeu o celular do 2FA | Comando do administrador para recuperar o acesso |

## P1: números

| Item | O que muda |
| --- | --- |
| Salvar cenário no simulador | Guardar e comparar cenários com nome, na API (nunca em `localStorage`) |
| D9 Mês em curso | Sem comparar mês parcial com mês cheio, nem dar taxa de poupança definitiva |
| D10 Patrimônio | Linha da reserva na ponte e aviso de que o dólar fica fora do histórico |
| D11 Renda fixa | "Saldo de DD/MM" no total e valor líquido pela curva |
| D12 Proventos | Projeção em faixa, com as cotas de hoje |
| D13 Preço teto | Taxa editável, "baseado em N meses" e o CDI ao lado |
| D14 Custo a informar | Nota nos totais que incluem ativos com custo incompleto |
| D15 Cotação velha | Data da cotação na lista de acompanhamento e nas Oportunidades |
| D16 Faixa de preço | Recusar janela com poucos pregões |
| D17 Ganhos | Teste de que os ganhos fecham entre si e a legenda "por que difere" |
| D18 Médias de Finanças | Marcar o mês sem extrato completo |
| D19 e O7 Amortização | Evento novo no ledger; separado, por mudar a base dos cálculos |

## P2: telas

| Tela | O que muda |
| --- | --- |
| Visão geral | Juntar os três cartões de ação (resto do T1); "Hoje no mercado" pela ordem do impacto em reais (T15) |
| Menu e cabeçalho | Título visível em 360 px (T2), "Resumos" para semana, mês e ano e Importar à vista (T3), glossário no menu (T12), modo "só gastos" (T6) |
| Metas | "Número mágico" e "Peso-alvo" no lugar dos vários sentidos de "meta" (T4) |
| Finanças | Abas em "Dia a dia" e "Configurar" (T5); a primeira conta pergunta "Quanto tem agora?" (T7) |
| Importar | "Toque para escolher" e os passos antes do envio (T8) |
| Lançamentos | Dizer como recuperar o que foi excluído; confirmar ao apagar comprovante (T9) |
| Análise e tabelas | Pista de que há mais ao lado e primeira coluna fixa (T11) |
| Família | Confirmar o e-mail antes de compartilhar; "Sair" à mão (T14) |
| Imposto, Agenda e Cadastro | Passo a passo do mês, filtro por tipo e edição em lote |
| Todas | Botões, etiquetas e seletores únicos (T13); textos de ajuda com uma frase e "Como é calculado" |
| Técnica | O1, O2, O3, O4 e O6; medir as consultas pesadas antes de mexer (O5) |

## P3: administração e endereço público

1. **Perfil de administrador:** criado só por linha de comando, exige 2FA e senha recente e não vê dado financeiro de ninguém.
2. **Tela Administração:** pessoas, convites, link de senha, recuperação de 2FA, aparelhos, saúde do sistema, backups e auditoria. Restaurar um backup continua por comando.
3. **Endereço público grátis:** Tailscale Funnel, com os dados e as chaves no computador do dono, que precisa ficar ligado (decisão de 2026-12-25, H8). Antes: IP real no limitador de tentativas, cópia do backup fora do computador, restauração testada e roteiro no celular. Publicar só com o OK do dono.

## P4: funcionalidades novas

1. Aviso de rebalancear (A11): em andamento. A1, A2, A6, A7 e A9 já saíram.
2. Quanto posso gastar por dia, assinatura que subiu e cobrança repetida (B1, B4 e B6).
3. Cofrinho dos gastos do ano, dívidas e financiamentos (SAC e Price), inflação pessoal e nota da saúde financeira (B2, B3, B5 e C3).
4. As outras ideias, na ordem das [pendências](plans/2026-12-07-pendencias.md).
