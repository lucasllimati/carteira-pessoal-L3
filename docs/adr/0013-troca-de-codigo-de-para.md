# 0013. Troca de código do ativo (de-para)

- **Status:** Aceito
- **Data:** 2026-11-29
- **Decisores:** o dono do projeto. Ele pediu um "de-para, pois o TRPL agora é ISAE4, NUBR33 virou ROXO34" e aprovou a implementação ("ok, implemente").

## Contexto

- **O problema:** o mesmo papel às vezes passa a negociar com outro código, por mudança de nome da empresa ou do BDR. O extrato da B3 traz o histórico com o código antigo e as compras novas com o novo, então a carteira mostrava dois ativos (TRPL4 e ISAE4) com posições e preço médio separados.
- **Restrições:**
  - importações idempotentes por `dedupe_key`;
  - preço médio, posição e IR derivados do ledger;
  - várias carteiras por pessoa.

## Decisão

- **Onde fica a troca:** na tabela `ticker_aliases`, por pessoa. A troca vale em todas as carteiras dela e é só de 1 para 1 (troca com proporção é desdobro ou grupamento).
- **Ao registrar ("TRPL4 agora é ISAE4"):**
  - as linhas do código antigo (negociações, eventos e proventos) passam a ter o novo, e o anterior fica em `ticker_before`;
  - classe, cadastro, preço teto e metas vão para o código novo, se ele ainda não tiver os seus;
  - o ledger de cada carteira é conferido de novo: se não fechar, nada é gravado.
- **As chaves de deduplicação não mudam.** Na importação, a chave sai do código do arquivo, como sempre; comparação, validação e gravação usam o código de hoje. Reimportar um extrato antigo com TRPL4 não duplica nada, e uma linha nova com TRPL4 entra como ISAE4.
- **Lançamentos à mão** com o código antigo também entram com o novo.
- **Cadeias e ciclos:** cadeias (A → B → C) são seguidas; ciclos e "trocar por ele mesmo" são recusados.
- **"Desfazer"** volta as linhas trocadas pelo `ticker_before`. Classe e cadastro movidos ficam no código novo.

## Alternativas

- **Mapear só na leitura** (guardar o código antigo e trocar ao ler): cada consulta que usa o código teria de conhecer a troca. São muitas (posições, IR, proventos, estimados da B3, cadastro), e esquecer uma junta errado ou duplica um estimado.
- **Evento corporativo de "troca":** pediria uma data e deixaria o histórico separado em dois códigos até ela, sem resolver a visão "um ativo só".

## Consequências

- **Relatórios fiscais:** o IR mensal e o IRPF passam a mostrar o código de hoje também nas operações de antes da troca. É o mesmo papel, com o mesmo custo, então o resultado e o preço médio não mudam. Só o rótulo do código antigo some do relatório (dúvida 21).
- **Desfazer depois de uma cadeia** (A → B e depois B → C) é melhor feito na ordem inversa.
- **Exportação LGPD v13:** traz as trocas. Apagar a conta apaga a tabela (cascade).
