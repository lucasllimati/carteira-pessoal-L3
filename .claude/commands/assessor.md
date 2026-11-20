---
description: Análise da carteira pelo assessor (concentração, metas × real, oportunidades pelo PM e preço teto, próximo aporte e, se pedido, notícias dos ativos), a partir do resumo baixado na tela Análise.
argument-hint: "<caminho do resumo-carteira-AAAA-MM-DD.json> [valor do aporte] [com notícias]"
---

1. Confira que `$ARGUMENTS` traz o caminho de um arquivo `resumo-carteira-*.json`. Sem ele, peça para a pessoa baixar o resumo em Análise → "Baixar resumo para o assessor" e informar o caminho.
2. Delegue ao agente `assessor-carteira` com:
   - o caminho do resumo;
   - o valor do aporte, se veio em `$ARGUMENTS`;
   - se a pessoa pediu notícias. Notícias só com pedido explícito: a busca envia só os códigos dos ativos.
3. Mostre o relatório do agente como ele veio. Não grave o relatório em arquivo dentro do repositório: ele tem valores reais.
