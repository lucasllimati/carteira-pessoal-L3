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
- **Regra única:** toda negociação, evento e provento guarda o código com que entrou (o do arquivo ou o digitado). O código de hoje é sempre `resolve(trocas, original)`; quando difere do original, o original fica em `ticker_before`. Registrar, desfazer ou redirecionar uma troca recalcula as linhas a partir do original, então cadeias (A → B → C) podem ser desfeitas em qualquer ordem e nada se perde.
- **Linhas novas** (importação e lançamento à mão) entram com o código do arquivo ou o digitado e passam pelo mesmo recálculo. A validação e a comparação com outras fontes usam o código de hoje. Editar um lançamento trocado mantém o código original.
- **As chaves de deduplicação não mudam** e saem do código do arquivo. Uma linha do arquivo conta como já importada se a chave dela existir com qualquer código do mesmo papel: o extrato baixado de novo pode trazer TRPL4 ou ISAE4 na mesma operação. Cada chave gravada reconhece uma linha só, então duas linhas iguais com códigos diferentes no mesmo arquivo não somem juntas.
- **Ao registrar ("TRPL4 agora é ISAE4"):**
  - classe, cadastro, preço teto e metas vão para o código novo; se o novo já tem os seus, valem os dele, e cada campo vazio é completado com o do antigo;
  - o ledger de cada carteira é conferido de novo: se não fechar, nada é gravado (a mensagem não traz quantidades);
  - a resposta conta as negociações juntadas que parecem repetir outra (mesmo lado, quantidade e preço até 5 dias de diferença, uma de cada código), para a pessoa conferir.
- **Estimados de proventos** (ADR 0011): o estimado que a pessoa excluiu com o código antigo continua excluído quando a B3 passa a anunciar pelo novo.
- **Cadeias e ciclos:** ciclos de qualquer tamanho, "trocar por ele mesmo", cadeias com mais de 20 trocas e papéis com mais de 10 códigos são recusados. O teto por papel limita o custo da importação: cada linha confere a chave de cada código do mesmo papel.
- **Redirecionar** (A → B virar A → D): as linhas de A vão para D. Classe, cadastro, teto e metas que já tinham ido para B ficam em B.
- **Confirmação na tela:** antes de juntar, a web mostra a posição dos dois códigos na carteira atual e pede confirmação ("só se for o mesmo papel").

## Alternativas

- **Mapear só na leitura** (guardar o código antigo e trocar ao ler): cada consulta que usa o código teria de conhecer a troca. São muitas (posições, IR, proventos, estimados da B3, cadastro), e esquecer uma junta errado ou duplica um estimado.
- **Evento corporativo de "troca":** pediria uma data e deixaria o histórico separado em dois códigos até ela, sem resolver a visão "um ativo só".

## Consequências

- **Relatórios fiscais:** o IR mensal e o IRPF passam a mostrar o código de hoje também nas operações de antes da troca. É o mesmo papel, com o mesmo custo, então o resultado e o preço médio não mudam. Só o rótulo do código antigo some do relatório (dúvida 21).
- **Desfazer** volta ao código original tudo o que entrou com ele, antes ou depois da troca. Classe, cadastro, teto e metas juntados ficam no código novo.
- **Downgrade da 0018:** volta cada linha ao código original, mas não devolve classe, cadastro, teto e metas juntados.
- **Exportação LGPD v13:** traz as trocas e o `ticker_before` de negociações, eventos e proventos. Apagar a conta apaga a tabela (cascade).
