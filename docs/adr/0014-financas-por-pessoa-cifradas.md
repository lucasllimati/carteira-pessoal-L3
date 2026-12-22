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
- **Conta certa:** o primeiro OFX grava o HMAC do número (sem zeros à esquerda; um número por conta da pessoa); um extrato de outra conta é recusado (a prévia avisa e sugere a conta), e desfazer a importação que gravou o número o esquece (se a conta ainda tiver esse número); a pessoa também pode esquecê-lo. Moeda diferente da conta (inclusive desconhecida) é recusada; vários extratos no mesmo arquivo e cartão (F2) também. FITID repetido no arquivo não perde lançamento. O nome do arquivo guardado troca sequências de 3 dígitos ou mais, com ou sem separadores, por `****` (bancos põem o número da conta no nome), e o nome da conta não aceita número de conta.
- **Categorias:** padrão em um nível (15 de gasto, 4 de receita), editáveis; apagar leva tudo para "Outros" / "Outras receitas", que não se apagam. Subcategorias ficam para depois.
- **Regras:** "descrição contém X" (o modelo aceita conta e faixa de valor; a F1 só cria pelo "aplicar a parecidos"); a mais específica vence; o texto casa com a descrição como está ou sem os números ("UBER *TRIP 8812" e "UBER *TRIP 9901"); regra de categoria de gasto só pega saídas e de receita só entradas. Escolha à mão nunca é trocada por regra. Reaplicar é só no que pode ter mudado: a regra nova (`POST /finance/rules`, no limite pesado) é avaliada sozinha em cada lançamento e a escolha completa só roda onde ela casa; apagar uma regra olha só o que ela casava; gravação em lote.
- **Transferência:** dois lançamentos ligados (mesmo valor, sinais opostos, contas diferentes, mesma moeda) não contam como gasto nem receita. O app sugere pares em até 3 dias, numa janela (o mês do resumo, ou 120 dias), com pareamento linear (um extrato hostil com milhares de valores iguais não trava a API); a pessoa confirma. Desfazer a importação, apagar o lançamento ou a conta desfaz a ligação e devolve o outro lado às regras.
- **Lançamento do arquivo:** data, valor e descrição vêm do banco; só categoria e observação mudam. Sai desfazendo a importação.
- **Busca por texto no navegador:** a lista do mês já vem decifrada para a pessoa; o texto procurado (às vezes um nome) não vai na URL nem no log de acesso.

### F2 (30/11/2026): cartões e planilhas

- **Cartão de crédito** é uma conta (`credit_card`) com dia de fechamento, dia de vencimento, limite e a conta que paga a fatura (da mesma pessoa, não cartão, mesma moeda; apagar a pagadora limpa o campo).
- **Fatura** derivada, nunca digitada: compra antes do dia do fechamento entra na fatura que fecha naquele mês; do dia em diante, na seguinte. Vence no mesmo mês do fechamento se o dia de vencimento é maior; senão, no seguinte. Dia que o mês não tem vira o último. A fatura leva o nome do mês do vencimento. Situação: aberta, fechada, paga ou vencida, pelo **saldo do cartão**: tudo o que se deve até o fechamento (o saldo inicial e todas as compras, mesmo as de antes da data dele: o cartão costuma ser cadastrado depois e a fatura antiga importada) menos tudo o que se pagou até o fechamento seguinte. Assim pagamento antecipado, parcial ou com sobra conta certo, e o que falta de faturas anteriores aparece até ser pago.
- **Pagamento** é transferência (saída na conta, entrada no cartão, ligadas): não é gasto, porque as compras já contaram pela data. Pode ser lançado na tela (o mesmo pagamento no mesmo dia não entra duas vezes; conta arquivada não paga) ou vir dos extratos: até a pessoa confirmar a transferência sugerida, o crédito conta como estorno, e a fatura avisa quantos estão pendentes.
- **Parcelas**: "PARCELA 3/10", "PARC 03/10", "3/10" ou "3 DE 10" no fim da descrição (até 48 parcelas; só o fim do texto é lido). A compra é o mesmo texto e total; estornos não contam. Sem a palavra parcela ("05/11" pode ser uma data), só com duas parcelas da compra. As que faltam aparecem como previstas nas faturas seguintes, mês a mês a partir da última que chegou e com o valor dela (a 1ª pode ter outros centavos); não são lançamentos e não somam no total nem no resumo. A fatura calcula só as que caem nela (no máximo duas contas por compra).
- **OFX de cartão** (`CCSTMTRS`) só entra em cartão, e o de conta (`STMTRS`) só em conta.
- **Planilha (CSV/XLSX)** com colunas escolhidas pela pessoa (data, descrição, valor ou débito e crédito, identificador opcional, formato da data, gasto positivo só com a coluna única de valor; com débito e crédito o lado vem da coluna): lembradas por conta (`table_mapping`); se as lembradas não servem para o arquivo, vale o modelo pronto pelo cabeçalho (Nubank conta e cartão); a prévia permite trocar as colunas. Lida com as defesas das planilhas da B3 e conta linhas preenchidas e caracteres enquanto lê (passou do teto, recusa; nada é truncado em silêncio); data de verdade do Excel e o resíduo de float valem. Coluna escolhida que pareça número de conta é recusada.
- **Chave de deduplicação** começa pela origem (`ofx|` como na F1, `table|` na planilha): o mesmo lançamento importado por OFX e por planilha na mesma conta entra duas vezes (as descrições e os identificadores das duas fontes não batem). Fica registrado como limite: use uma fonte por conta.
- **Custo:** a fatura e a prévia de importação passam por uma trava por pessoa (como os relatórios), e a fatura só decifra 48 meses do cartão para as parcelas.

## Alternativas

- **Um leitor por banco:** frágil (layout muda sem aviso) e muito código para pouco ganho sobre o OFX.
- **Pluggy agora:** dados a um terceiro (exige opt-in), custo e consentimento renovado; fica para depois.
- **Descrição em claro com índice de texto:** busca no banco seria mais rápida, mas o nome de terceiros ficaria legível num dump. Com poucos milhares de lançamentos por ano, decifrar em memória basta.

## Consequências

- **Busca e regras em memória:** cada mudança de regra decifra os lançamentos da pessoa (tetos: 50 mil lançamentos, 500 regras, 30 contas, 100 categorias).
- **Chave mestra trocada:** os dados de Finanças não abrem (503 com a explicação), como o 2FA.
- **LGPD:** exportação v15 com Finanças decifrada para a própria pessoa (sem chaves internas nem HMAC); apagar a conta apaga tudo (cascade).

## Atualização de 21/12/2026: grupos do orçamento pela receita do mês

- **Decisão da pessoa dona:** quem cria os grupos (nome, % da receita e categorias de gasto) é a própria pessoa; o app não sugere grupo nem porcentagem. A base é a **receita real do mês** (entradas menos estornos, só em reais, sem transferências nem categorias neutras), a mesma do resumo.
- **Dados:** `finance_budget_groups` (nome P3, % P2) e `finance_budget_group_members` (uma categoria em no máximo um grupo), por pessoa, com FK composta e cascade (0061). A meta em reais não é gravada: sai da % e da receita do mês, em centavos com arredondamento bancário. Sem receita no mês não há meta; a linha mostra só o gasto.
- **Situação:** a mesma regra do orçamento por categoria (aviso em 80%, estourado acima de 100%). Pôr uma categoria num grupo tira ela do grupo em que estava. A soma das % pode passar de 100 (a tela avisa, não impede).
- **Limites e exportação:** 20 grupos por pessoa e 200 categorias por grupo; exportação v44 com os grupos.

## Atualização de 22/12/2026: lançamentos recorrentes

- **Decisão (proposta minha, a pessoa dona pode corrigir):** nada é lançado sozinho. O modelo (`finance_recurring`: descrição cifrada, conta, categoria opcional, valor com sinal, dia do mês, a cada N meses, começo e fim) só gera **ocorrências** no mês aberto, e cada uma espera um toque: Lançar (cria o lançamento no dia previsto), Outro valor (conta variável, no mesmo sentido; abre com a média dos últimos até 3 lançamentos que o próprio modelo criou nos 6 meses anteriores, derivada na leitura e sem nada gravado) ou Pular. Sem tarefa em segundo plano, porque o extrato OFX do mesmo lançamento pode chegar depois e duplicaria sem a pessoa ver.
- **Estado por mês:** `finance_recurring_months` guarda só `posted` (com o lançamento) ou `skipped`; sem linha, está em aberto. Um registro por mês e modelo (único), então o mesmo mês nunca lança duas vezes. Apagar o lançamento reabre o mês (FK com cascade).
- **"Já está nos lançamentos":** derivado, não gravado: um lançamento do mês na mesma conta, no mesmo sentido e até 10% diferente do esperado (a previsão de gastos usa 30%, mas por categoria). Ainda dá para lançar mesmo assim ou pular.
- **Limite conhecido:** lançar à mão (sem passar pelo recorrente) e importar depois o OFX do mesmo lançamento pode duplicar, como qualquer lançamento à mão.
- **Importação sem duplicar o recorrente (proposta minha, 22/12/2026):** a prévia marca a linha do extrato que parece um lançamento **criado por um recorrente** (mesma conta e sentido, valor até 10% diferente e data até 7 dias do lançamento) e a importação a deixa de fora por padrão, com a opção de importar mesmo assim (`skip_recurring`). Só contam lançamentos ligados a um mês `posted`; um lançamento serve a uma só linha (também entre os arquivos do lote) e um que já tenha linha de extrato não casa com outra. No lote, a linha deixada de fora num arquivo conta como repetida nos seguintes. Alternativas rejeitadas: trocar ou apagar o lançamento do recorrente ao importar (perderia nota, etiquetas e comprovantes) e ligar sozinho sem avisar. **Limites conhecidos:** o arquivo importado com linhas deixadas de fora fica registrado pelo hash e a linha não é gravada; para trazê-la de volta (inclusive se o lançamento do recorrente for apagado depois), desfazer a importação e importar de novo sem a opção. A garantia de um lançamento servir a uma linha só vale dentro de um pedido (arquivo único ou lote), porque o vínculo não é gravado: dois arquivos em pedidos separados deixam de fora uma linha parecida cada um.
- **Limites e exportação:** 200 modelos por pessoa; ocorrências de conta arquivada ficam escondidas; exportação v45 com os modelos e os meses.
