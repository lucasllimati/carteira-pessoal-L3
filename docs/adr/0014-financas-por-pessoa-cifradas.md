# 0014. Finanças por pessoa, com descrições cifradas e OFX genérico

- **Status:** Aceito
- **Data:** 2026-11-29
- **Decisores:** o dono do projeto. Ele pediu "implemente o finanças" e, depois do desenho em `docs/plans/2026-11-23-finance-hub.md`, "inicie a finanças" (fase F1).

## Contexto

- **O pedido:** contas, cartões e gastos do dia a dia junto com os investimentos, com categorias que aprendem, orçamento e previsão (plano de 23/11, fases F1 a F3).
- **Dados sensíveis novos:** a descrição de um PIX traz o nome de terceiros, e o número da conta identifica a pessoa no banco.
- **Restrições:** dinheiro em `Decimal`, isolamento por `user_id`, importação idempotente, dados fora da máquina só com opt-in, nada de raspagem de site de banco.

## Decisão

- **Escopo por pessoa**, não por carteira de investimentos: as carteiras (ADR 0009) continuam só para investimentos. O saldo parado na corretora (Rico, XP) segue em Investimentos.
- **Entrada:** OFX genérico (v1 SGML e v2 XML), lido **sem parser XML** (tags por expressão regular: nada de entidade externa ou DTD), mais lançamento à mão. CSV/XLSX com mapeamento e cartões ficam para a F2; Open Finance (Pluggy) só no futuro, com opt-in.
- **Cifra:** descrição e observação dos lançamentos, texto das regras e os 4 últimos dígitos da conta são cifrados com a chave de dados da pessoa (AES-256-GCM, contexto por coluna e pessoa). As regras rodam em memória depois de decifrar.
- **HMAC no lugar de hash:** a chave de deduplicação (FITID, ou data + valor + descrição + ordem) e o número da conta viram HMAC com chave derivada da mestra e a pessoa. Um dump do banco não confirma palpites de valor ou descrição, e o número da conta nunca fica em claro.
- **Conta certa:** o primeiro OFX grava o HMAC do número; um extrato de outra conta é recusado (a prévia avisa e sugere a conta). Moeda diferente da conta também é recusada.
- **Categorias:** padrão em um nível (15 de gasto, 4 de receita), editáveis; apagar leva tudo para "Outros" / "Outras receitas", que não se apagam. Subcategorias ficam para depois.
- **Regras:** "descrição contém X" (opcionalmente numa conta e faixa de valor); a mais específica vence. Escolha à mão nunca é trocada por regra. "Aplicar a parecidos" cria a regra com a descrição sem os números que mudam e reaplica a tudo.
- **Transferência:** dois lançamentos ligados (mesmo valor, sinais opostos, contas diferentes, mesma moeda) não contam como gasto nem receita. O app sugere pares em até 3 dias; a pessoa confirma.
- **Lançamento do arquivo:** data, valor e descrição vêm do banco; só categoria e observação mudam. Sai desfazendo a importação.

## Alternativas

- **Um leitor por banco:** frágil (layout muda sem aviso) e muito código para pouco ganho sobre o OFX.
- **Pluggy agora:** dados a um terceiro (exige opt-in), custo e consentimento renovado; fica para depois.
- **Descrição em claro com índice de texto:** busca no banco seria mais rápida, mas o nome de terceiros ficaria legível num dump. Com poucos milhares de lançamentos por ano, decifrar em memória basta.

## Consequências

- **Busca e regras em memória:** cada mudança de regra decifra os lançamentos da pessoa (tetos: 50 mil lançamentos, 500 regras, 30 contas, 100 categorias).
- **Chave mestra trocada:** os dados de Finanças não abrem (503 com a explicação), como o 2FA.
- **LGPD:** exportação v15 com Finanças decifrada para a própria pessoa (sem chaves internas nem HMAC); apagar a conta apaga tudo (cascade).
