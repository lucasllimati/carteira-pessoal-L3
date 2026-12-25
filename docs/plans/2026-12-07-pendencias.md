# Pendências que dependem do dono (2026-12-07)

Lista viva do que **não** dá para implementar sem material, decisão ou conta do dono.
Tudo o que não depende dele segue sendo implementado em PRs pequenos; ao resolver um
item abaixo, marque-o e registre o PR.

Conferida de novo em 2026-12-18: as decisões D1 a D5 estão tomadas e implementadas; seguem abertos os itens M1 a M9 e as dúvidas fiscais abaixo.

## O que falta, num lugar só (2026-12-25)

O detalhe de cada item está nas tabelas mais abaixo.

**Para continuar o desenvolvimento, nesta ordem (nada depende de você):**

1. Renda fixa apagada fica apagada, mesmo ao reenviar o extrato (ordem 15).
2. Histórico de preços do Tesouro no gráfico Real × projetado (ordem 17).
3. Gastos: cofrinho dos gastos do ano (B3), dívidas e financiamentos (B2), inflação pessoal (B5), nota da saúde financeira (C3), gasto fora do padrão (C5), para onde vai a sobra (B10), cashback e milhas (B7), pergunta livre (C7).
4. Investimentos: prejuízo que pode ser usado (A3), quanto custa a carteira (A4), e se eu não tivesse vendido (A5), carteira de referência (A10), projeção em faixa e chance de bater a meta (C2 e C1).
5. Fechamento e imposto: lista para o IRPF (D2) e revisão do trimestre (D4).
6. O que a revisão geral deixou nas prioridades P2 (telas) e P3 (administração e endereço público) do [roadmap](../roadmap.md).

**Só você pode fazer:**

1. Atualizar o banco, com o Docker ligado: `uv run alembic -c apps/api/alembic.ini upgrade head` (entram as migrações 0067, 0068, 0071 e 0072, se ainda não rodou).
2. Informar a corretora nas compras que aparecem como "Sem corretora" (Lançamentos, preenchimento em lote).
3. Criar a chave gratuita da Massive e pôr `MASSIVE_API_KEY` no `.env`, para o dia do pagamento dos proventos dos EUA.
4. Completar o CNPJ do TRXF11 no cadastro: 28.548.288/0001-52.
5. Conferir no extrato da corretora se o rendimento do SGOV cai inteiro ou com 30% a menos, e responder as dúvidas 23, 33 e 34.
6. Rever o limite por ativo em Análise → Risco: o peso agora é sobre a carteira inteira.
7. Corrigir `.claude/rules/pipelines.md`, linha 28: ainda diz que day trade é recusado (o arquivo é editado só por você, ADR 0011).
8. Mandar ou decidir os itens M1 a M9, a preparação do computador (H1 a H7) e o relatório para a família (D3).

**Esperam fonte oficial:** previdência (A8) e calendário do ano (D1). **Com prazo:** o aviso aceito do Pillow vence em 2027-01-21.

## Decisões

| # | Pendência | Recomendação | Status |
| --- | --- | --- | --- |
| D1 | "Para terceiros (a receber)" fica fora das médias de gasto e da taxa de poupança? | Sim | decidido (implementado) |
| D2 | Item 15: gasto médio contra a cobertura da reserva (depende de D1) | Fazer depois de D1 | decidido (implementado) |
| D3 | Retenção da auditoria | 2 anos | decidido (2 anos) e implementado: `AUDIT_RETENTION_DAYS` (padrão 730) na limpeza periódica; exportação em páginas |
| D4 | Destino da segunda cópia do backup (pasta, disco ou nuvem) | Pasta fora do projeto, opcional e desligada por padrão | decidido e implementado: `BACKUP_COPY_DIR` (arquivo já cifrado, mesma retenção, recusada dentro do repositório) |
| D5 | Item 17: média de proventos do ano ÷ mês atual no número mágico | Não mudar: é regra explícita do dono | decidido (mantido) |

## Material ou conta que só o dono tem

| # | Pendência | Como conseguir | Status |
| --- | --- | --- | --- |
| M1 | IRPF do aluguel (texto oficial 2026) | Perguntão do IRPF da Receita; colar o trecho e o link | aberto |
| M2 | Arquivo "Posição" da B3 anonimizado | Portal do Investidor, Extratos; anonimizar e guardar em `anonimizado` | aberto |
| M3 | CSV de corretora estrangeira anonimizado | Exportar o histórico, remover nome e conta | aberto |
| M4 | Fonte fiscal para os recibos | Norma ou guia da Receita para o tipo de recibo desejado | aberto |
| M5 | Casos reais de IR no exterior | A apuração já existe (aba Exterior, 2026-12-18); falta conferir com um caso seu: dividendos com imposto retido, ganho de capital e REITs | aberto |
| M6 | Domínio e HTTPS no Cloudflare (necessário para notificações push) | Domínio no Cloudflare, túnel `cloudflared`, `TRUST_CLOUDFLARE_IP=true` antes de expor | aberto |
| M7 | Pluggy e consentimento para IA | Chaves do Pluggy só no `.env`; envio a terceiros só com opt-in | aberto |
| M8 | Fonte da série do IFIX | Link público ou arquivo (CSV da B3) | aberto |
| M9 | Nota de aluguel real para conferir o aviso "resumo não bate" | Versão anonimizada | aberto |

## Para quando você testar no celular (revisão de 2026-12-23)

Decisão do dono em 2026-12-23: ainda não está testando o app no celular, então o que só faz sentido com o aparelho na mão fica em segundo plano, registrado aqui com o detalhe de como será feito.

| # | Pendência | Como será implementada | Status |
| --- | --- | --- | --- |
| C1 | **E3: perder o celular com 2FA ligado e não ter guardado os códigos de recuperação não tem saída.** O app gera 10 códigos de uso único ao ligar o 2FA, mas quem não os guardou depende do dono, e o `admin.py` não tem comando para desligar o 2FA (a redefinição de senha apaga as passkeys, mas não o TOTP) | 1) Comando `admin disable-2fa <e-mail>`: acha a pessoa pelo hash do e-mail, apaga o segredo TOTP (`second_factor`), com `--passkeys` apaga também as chaves de acesso, encerra todas as sessões dela e grava a auditoria `second_factor.disabled_by_admin` ("2FA desligado pelo administrador"); imprime o próximo passo ("entre só com a senha e ligue o 2FA de novo"). 2) Runbook `docs/runbooks/lost-phone.md`: confirmar a identidade por outro canal antes (voz ou mensagem conhecida), nunca por e-mail ou mensagem nova. 3) Aviso ao ligar o 2FA em Conta: "Sem o celular e sem os códigos você perde o acesso; avise quem administra". 4) Teste de integração (apaga só a pessoa pedida, encerra as sessões, registra a auditoria, e-mail inexistente não revela nada) e linha STRIDE no threat model (recuperação por administrador: engenharia social, auditoria obrigatória). 5) Ao ligar o 2FA, reforçar que os 10 códigos de recuperação só aparecem uma vez e pedir uma confirmação de que foram guardados | aberto: fazer ao começar a testar no celular |
| C2 | Roteiro de teste no celular (instalar como app, ligar o 2FA com um autenticador, passkey com digital ou rosto, "ocultar valores", sair por inatividade, importar no toque) | Roteiro curto em `docs/runbooks/` com o resultado esperado de cada passo; depende da hospedagem em HTTPS (M6) | aberto |
| C3 | Conferir no celular o que a revisão de 2026-12-23 (E5 e E10) entregou só com teste de tela: o cartão "Instalar no celular" (os passos de iPhone e Android batem com o que o aparelho mostra) e a faixa "Proteja sua conta" (cabe em 360 px, "Agora não" some por 7 dias) | Abrir pelo endereço https depois de M6, seguir os passos do cartão, conferir o ícone e a tela cheia; ligar o 2FA e ver a faixa sumir | aberto (depende de M6) |

## O que a revisão de 2026-12-23 já virou código (sem depender de você)

Registro curto do que foi implementado, para você saber o que esperar. O detalhe de cada item está no PR citado e na [revisão](2026-12-23-revisao-geral.md).

| # | O que mudou | Como ficou | Onde |
| --- | --- | --- | --- |
| R4 | Teste que garante o anti-CSRF em toda rota que altera dados | `tests/test_csrf_coverage.py` lê o OpenAPI do app e reprova qualquer POST, PUT, PATCH ou DELETE sem o header `x-carteira-client`; a lista de isenções nasce vazia (as 130 rotas de hoje passam) | PR do R4 e R12 |
| R12 | Lista de senhas comuns | O cadastro e a troca de senha recusam as 10 mil senhas mais usadas (lista offline do SecLists, licença MIT), também com números, símbolos e espaços no meio ("Dragon-2026-2026"); frases com várias palavras passam. Nada sai do computador | PR do R4 e R12 |
| D6 | O mesmo número com vários nomes | O custo (o que você pagou pelo que ainda tem) agora é **"Valor aplicado (custo)"** na Visão geral, Posições, Análise, Ativo, Resultado, Cadastro e Família; "Investido hoje" ficou só para o valor de hoje. Um teste falha se um nome antigo voltar; o vocabulário está em `docs/architecture/textos-da-interface.md` | PR do D6 |
| D1 | Média de proventos por mês | Divide pelos meses fechados desde o primeiro provento (no máximo 12), e a tela diz "5 de 12 meses". "Proventos cobrem" e a meta de renda passiva usam o mesmo número. O número mágico não muda (decisão D5) | PR do D1 a D4 |
| D2 | Estimado dentro do recebido | "dos quais R$ X estimados" em Proventos, na Visão geral e na visão da família | PR do D1 a D4 |
| D3 | Estorno no cartão virava receita | O que entra no cartão sem categoria não é receita: fica fora da conta e o Resumo de Finanças e o Fechamento avisam o que fazer. **Diferente da sugestão:** não abate o gasto sozinho, porque pode ser o pagamento da fatura | PR do D1 a D4 |
| D5 | Duas bases para o peso | O % do ativo é sobre a carteira inteira da moeda, com a renda fixa, na Visão geral, Posições, Análise, simulação de venda e visão da família. O limite por ativo e o plano de aporte usam o mesmo peso: quem tem renda fixa vê pesos menores do que antes e pode querer rever o limite | #520 |
| D4 | Saldo projetado contava o mês em dobro | No mês em curso entra só o que falta para as médias ou o que se sabe que ainda vem, o maior | PR do D1 a D4 |
| E4a | Privacidade neste navegador | Em Conta, o cartão **Privacidade neste navegador**: "Abrir sempre com os valores ocultos" (uma vez por abertura; o olho revela e fica revelado até a próxima) e "Sair sozinho depois de ficar parado" (nunca, 5, 15, 30 min ou 1 h; padrão nunca). A saída encerra a sessão no servidor e a tela de entrada diz uma vez "Você saiu da conta por ficar um tempo sem usar o app". Computador suspenso conta como parado e o primeiro toque ao acordar não salva a sessão; outra aba em uso mantém a sessão. Só neste navegador, por pessoa (chave com resumo do e-mail), nada vai ao servidor. **Falta (E4b):** lista "Aparelhos conectados" com último uso e a sessão que renova em vez dos 30 dias fixos (R3), que precisam de colunas novas, migração e o `security-auditor`. | PR do E4a |
| E5 | Convite que ensina | Mensagem pronta no runbook do convite (senha de 12+ caracteres, proteger a conta, instalar no celular) e cartão **Instalar no celular** em Conta (iPhone, Android e computador; avisa se a tela foi aberta sem https). **Falta você:** mandar a mensagem com o link, e ter o endereço https (M6) para o celular instalar | PR do E5, E9 e E10 |
| E7 | Listas de "o que comprar" sem viés e com o limite por ativo | Oportunidades: etiquetas do preço médio em cinza ("abaixo do que você pagou"), o preço médio não ordena a lista (abaixo do teto primeiro, do mais folgado ao mais apertado) e aviso para quem já passou do limite por ativo. "Comprar para rebalancear" (Análise e Visão geral) e o **plano de aporte** deixam de fora quem passou do limite por ativo e dizem quem. As três listas terminam com "Não é recomendação de compra". **Limite conhecido:** o limite não corta quanto um ativo abaixo dele recebe (o aporte pode levá-lo além); se você quiser, dá para limitar o aporte ao que cabe até o limite | #502 (web) e PR do plano de aporte |
| E8 | Atividade recente em português e plural correto | Toda ação da auditoria tem frase própria (código desconhecido vira "Alteração na conta") e o plural concorda ("1 lançamento novo"); um teste falha se a API gravar um código sem frase | #498 |
| E9 | Texto honesto sobre quem vê os dados | A tela de entrada e Conta dizem que quem cuida do app guarda a chave e, tecnicamente, consegue abrir os dados. **Diferente da sugestão:** não escrevi "você vê tudo o que foi feito em Atividade", porque só o link de redefinição de senha gerado pelo administrador fica registrado; quem abre o banco direto não deixa rastro | PR do E5, E9 e E10 |
| E10 | Proteger a conta logo no começo | Faixa "Proteja sua conta (2 min)" em qualquer tela enquanto a verificação em duas etapas estiver desligada (esconde por 7 dias com "Agora não"; a chave de acesso não apaga a faixa, porque a senha continua valendo, ADR 0022), segurança no topo de Conta, "chave de acesso (digital, rosto ou PIN)" no lugar de "passkey" e o erro de endereço sem `WEBAUTHN_RP_ID` pede para avisar quem cuida do app. As mensagens de erro da API ainda dizem "passkey" | PR do E5, E9 e E10 |

## Pedidos de 2026-12-24, uma entrega por vez

A ordem única: os seus pedidos (N1 a N7) e o que falta das [novas ideias](2026-12-24-novas-ideias.md). Cada linha vira um PR (as ideias maiores, um por ideia).

| Ordem | Entrega | O que muda | Status |
| --- | --- | --- | --- |
| 1 | N1 Novo lançamento | "Venda" em vermelho; corretora em cada compra e venda, com filtro e preenchimento em lote; compra e venda no mesmo dia em dólar; venda maior que a posição gravada para corrigir depois; fim do aviso falso de recibo de subscrição sem movimento guardado | #514 e #516 |
| 2 | N2 Buscar eventos | Desdobramentos, grupamentos e bonificações buscados na B3 e no Yahoo, com um clique para lançar o que falta | #518 |
| 3 | Números que não batem | D1 a D4 da revisão (ver a tabela acima) | PR do D1 a D4 |
| 4 | N3 Posições por classe | Uma caixa por classe, que se arrasta para mudar de ordem, com a lista ordenável por qualquer coluna, a corretora, o gráfico pequeno (30 dias, 90 dias, 12 meses) e a variação por período. Junto, D5: o peso de cada ativo é sobre a carteira inteira em todas as telas, e o limite por ativo segue esse peso. **Falta:** o gráfico pequeno nas outras listas de ativos | #520 |
| 5 | N4 Dados dos FIIs | P/VP, valor patrimonial, vacância e cotistas (CVM) na página do fundo; P/VP em Posições; dividend yield de 12 meses em todo ativo. O último rendimento e o yield on cost já estavam no card de proventos. Corrigido o CNPJ trocado do TRXF11 | #526 |
| 6 | D7 e D8 | Exterior passou a ser a região do cadastro (BDR conta, mesmo em reais), na meta e na distribuição; o aporte do mês soma bolsa e renda fixa no Fechamento, nas Metas e no simulador | #528 |
| 7 | Modo de produção | B1 da revisão: `pnpm start:prod` e o [runbook](../runbooks/production.md), que também cobre o túnel. **Falta:** o dono testar o túnel de verdade | #530 |
| 8 | N5 Aparelhos conectados | Ver onde a conta está aberta e encerrar um aparelho; a sessão acaba com 14 dias sem uso e renova com o uso até 90 dias (E4b e R3); em produção, cookies `__Host-` (R2) | #531 |
| 9 | N6 Tesouro Selic com taxa | "Selic + 0,116%" como indexador próprio, com a Selic diária do Banco Central | #532 |
| 10 | N7 Proventos do exterior | Passou na frente a seu pedido. Os proventos em dólar entram já sem os 30% retidos nos EUA, com o bruto ao lado, e a página de cada ativo mostra o que ele já pagou e desdobrou desde 2000. O dia do pagamento vem da Massive, com a chave gratuita que só o dono pode criar. **Sem fonte confirmada:** provento anunciado antes da data-ex | #522 e #525 |
| 11 | P2 Importar a partir de uma data | Escolher a data de corte ao enviar o arquivo e ver o que ficou de fora | neste PR |
| 12 | Ideias pequenas de investimentos | A1, A2, A6, A7, A9 e A11 | pronto |
| 13 | Ideias pequenas de gastos | B1, B4, B6, B8, B9, C4 e C6 | pronto |
| 14 | Ideias maiores | A3, A4, A5, A10, B2, B3, B5, B7, B10, C1, C2, C3, C5, C7, D2 e D4 | na fila |
| 15 | Renda fixa apagada fica apagada | Lembrar o aporte ou resgate importado que a pessoa apagou, como já acontece com compras, proventos e eventos: hoje ele volta se um extrato sobreposto for enviado (achado da revisão do P2) | na fila |
| 16 | Real × projetado na renda fixa (A12, pedido do dono) | No detalhe de cada investimento com a taxa cadastrada, o gráfico da curva desde a aplicação, com as taxas de cada época, ao lado dos saldos informados e do preço do Tesouro | neste PR |
| 17 | Histórico de preços do Tesouro no gráfico | Hoje entra só o preço mais recente do título; o arquivo público tem todos os dias desde 2002 e daria a linha do valor de mercado desde a compra | na fila |
| 18 | Gráficos por corretora (pedido do dono) | Em Análise → Risco, a distribuição em vários gráficos lado a lado: tipo, corretora, ativo, setor, segmento, nacional × internacional, gestora e administrador, com um filtro de classe para todos | pronto |

## Novas ideias de 2026-12-24: o que já existe e o que falta

Cada ideia de [`2026-12-24-novas-ideias.md`](2026-12-24-novas-ideias.md) foi conferida no código em 2026-12-24. Os códigos são os daquele documento (não confundir com as decisões D1 a D5 nem com os itens da revisão). "Ordem" é a da tabela acima.

| Ideia | Situação | O que há hoje | O que falta | Ordem |
| --- | --- | --- | --- | --- |
| A1 Simular uma venda | pronto | "Simular venda" em Posições e na página do ativo: ganho, IR, isenção, prejuízo usado e peso na carteira inteira | Nada | 12 |
| A2 Quanto cabe na isenção | pronto | "Ainda cabem R$ X" em Imposto, no simulador de venda e na Visão geral (no mês com venda) | Nada | 12 |
| A3 Prejuízo que pode ser usado | falta | O prejuízo a compensar por categoria | A lista das posições no negativo e o efeito no IR; `tax-validator` | 14 |
| A4 Quanto custa a carteira | em parte | Corretagem e taxas somadas em Vendas | Custódia, taxa de administração informada, IOF e o % do patrimônio | 14 |
| A5 E se eu não tivesse vendido | falta | O resultado de cada venda | O valor de hoje das cotas vendidas e os proventos perdidos | 14 |
| A6 Escada de vencimentos | pronto | Em Renda fixa: colunas por ano e indexador, e a tabela por faixa de prazo (com o que já venceu) | Nada | 12 |
| A7 Comparador de renda fixa | pronto | Aba "Comparador" em Renda fixa: líquido por opção no mesmo prazo, taxa líquida ao ano e CDB equivalente (caso rf-002) | Nada | 12 |
| A8 Previdência | falta | Nada | Fonte legal com vigência para o limite e as tabelas | espera fonte |
| A9 Bola de neve | pronto | Em Análise, abaixo do "Ano a ano": quanto do dinheiro novo de cada ano veio de proventos, e o acumulado | Nada | 12 |
| A10 Carteira de referência | falta | Comparação com índices | Definir a carteira teórica e comparar | 14 |
| A11 Lembrete de rebalancear | pronto | Em Análise → Risco: aviso por distância da meta e a cada N meses, na Visão geral, no Resumo da semana e na Agenda | Nada | 12 |
| B1 Quanto gastar por dia | pronto | Em Finanças → Resumo: o valor por dia até o fim do mês, a conta aberta e o aviso de dinheiro em conta que não cobre o que vence | Nada | 13 |
| B2 Dívidas e financiamentos | falta | Nada | Modelo, migração e ADR | 14 |
| B3 Cofrinho dos gastos do ano | em parte | Objetivos e previsões a cada N meses | Quanto guardar por mês para cada previsão | 14 |
| B4 Assinatura mais cara ou repetida | pronto | Em Finanças → Resumo: "Cobranças para conferir" e a soma de tarifas e IOF do ano | Nada | 13 |
| B5 Inflação pessoal | falta | Gasto por categoria e o IPCA de 12 meses | A comparação | 14 |
| B6 Estilo de vida | pronto | Em Finanças → Tendências: renda e gasto contra os mesmos meses do ano anterior, com quanto do aumento virou gasto | Nada | 13 |
| B7 Cashback e milhas | falta | Nada | Modelo e tela | 14 |
| B8 Preço em horas de trabalho | pronto | Em Finanças → Resumo, "Gastos do mês": a opção, desligada por padrão, mostra o tempo de trabalho de cada categoria | Nada | 13 |
| B9 Desafios do mês | pronto | Em Finanças → Orçamento: gastar menos do que o costume numa categoria; resultado no Fechamento | Nada | 13 |
| B10 Para onde vai a sobra | em parte | Sobra, reserva, metas e plano de aporte em telas separadas | A ordem sugerida num lugar só | 14 |
| C1 Chance de bater a meta | falta | Simulador de um número só | A simulação e a faixa de 10% a 90% | 14 |
| C2 Projeção em faixa | em parte | Simulador com cenários | O gráfico em leque | 14 |
| C3 Nota da saúde financeira | falta | Reserva em meses, taxa de poupança e cobertura | A nota com os critérios abertos | 14 |
| C4 Mapa de calor | pronto | Em Finanças → Tendências: gasto médio por dia da semana e por dia do mês, em até 12 meses fechados | Nada | 13 |
| C5 Gasto fora do padrão | falta | O aviso parecido dos ativos | O mesmo em Finanças, com "está certo" | 14 |
| C6 Ano contra ano | pronto | Em Finanças → Tendências: o mês ou o ano até aqui contra o mesmo período do ano passado, por categoria (os proventos, em Proventos) | Nada | 13 |
| C7 Pergunta livre | em parte | Filtros em cada tela | Filtros salvos e CSV de Finanças | 14 |
| D1 Calendário do ano | em parte | Agenda de 60 dias, com arquivo | Datas oficiais do ano, com fonte | espera fonte |
| D2 Lista para o IRPF | em parte | Conferência do ano e pacote do contador | No pacote: exterior, aluguel, prejuízo a compensar e IRRF que sobrou; a lista do que falta | 14 |
| D3 Relatório para a família | em parte | Visão compartilhada | A página do mês; as metas ficaram fora pelo ADR 0018 | espera a sua decisão |
| D4 Revisão do trimestre | falta | Resumo da semana e Fechamento do mês | A tela guiada | 14 |

## Computador e conta que vão servir o app (pré-voo de segurança)

Do relatório do auditor em [`2026-12-23-revisao-geral.md`](2026-12-23-revisao-geral.md), seção 4.3. São itens que só você faz na sua máquina ou nas suas contas; o que é código está sendo feito em PRs.

| # | Pendência | Como fazer | Status |
| --- | --- | --- | --- |
| H1 | B2: Cloudflare Access sem hostname órfão | Política por e-mail com provedor de identidade com MFA; Bypass só em `/manifest.webmanifest`, `/icons/*` e `/apple-icon.png`; conferir que todo hostname do túnel tem política | aberto (depende de M6) |
| H2 | B5: 2FA em cada conta antes de convidar (a chave de acesso não substitui: a senha continua valendo) | Ligar na sua conta e conferir em Conta; para a família, a faixa "Proteja sua conta" (E10) leva a pessoa até lá | aberto |
| H3 | B6: disco cifrado no computador que serve o app | BitLocker (Windows Pro); guardar a chave de recuperação fora do computador | aberto |
| H4 | B7: backup com cópia fora da máquina e restauração testada | `BACKUP_COPY_DIR` apontando para fora do computador; restaurar uma vez em banco vazio; guardar fora dele a chave privada do `age`, `APP_MASTER_KEY` e `APP_HASH_KEY` | aberto |
| H5 | B8: portas só em loopback | Firewall do Windows sem regra de entrada para 3000, 8000 e 5432; nunca `docker run -p 8000:8000` | aberto |
| H6 | R9 e R11: serviços que sobem sozinhos e servidor separado do desenvolvimento | Serviços do Windows (ou mini PC Linux com `systemd`) para API, web e `cloudflared`; usuário do sistema próprio e `.env` e backups fora do repositório | aberto |
| H7 | R10: limite de requisições na borda | Regra no Cloudflare para `/api/auth/*` e `/api/auth/passkey/options` | aberto (depende de M6) |
| H8 | Escolher o caminho de hospedagem (A Cloudflare ou B Tailscale) | Seção 4.2 da revisão | decidido em 2026-12-25: Tailscale Funnel (ver o P3 do [roadmap](../roadmap.md)) |

## Dúvidas fiscais que esperam a sua resposta

Estão em [`docs/fiscal/duvidas.md`](../fiscal/duvidas.md). Enquanto não houver fonte legal ou decisão sua, o app usa a regra mais conservadora e mostra "para conferir". Abertas em 2026-12-18 (as dúvidas 3, 6, 7, 12, 14 e 26 você decidiu manter como estão; a 10, a 11 (com o resgate parcial pelo custo proporcional), a 18 e a 30 (JCP a receber como lembrete sem código) estão feitas):

| # | Tema | O que falta decidir |
| --- | --- | --- |
| 23 | Aluguel | Regras da remuneração e do reembolso (junto com M1) |
| 33 | Exterior | Compra e venda do mesmo ativo no mesmo dia em dólar: o app tira a venda primeiro do que você já tinha e só depois das compras do dia. A lei não fala da ordem; confirme se quer assim (caso exterior-003) |
| 34 | Exterior | Provento estimado em dólar: o app desconta 30% em todos. Confira no informe da corretora quanto ela reteve de fato, sobretudo no SGOV, que pode ter parte isenta (caso exterior-004). Não muda o imposto a pagar |
