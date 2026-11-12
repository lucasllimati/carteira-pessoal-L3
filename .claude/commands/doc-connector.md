---
description: Gera/atualiza o README de um conector ou importação e o dicionário de dados das tabelas que ele alimenta (Markdown + Mermaid).
argument-hint: "<nome-do-conector>"
---

Conector: $ARGUMENTS

1. Carregue a skill `data-doc`.
2. Localize com Glob `apps/api/src/carteira/adapters/connectors/$ARGUMENTS/**` e os testes/fixtures correspondentes.
3. Escreva/atualize `README.md` do conector: fonte e como obter o arquivo/credencial, formato, mapeamento campo a campo (origem → coluna canônica), regras de `dedupe_key`, validações, limitações conhecidas, se envia dados a terceiros.
4. Atualize `docs/data/<dominio>.md` das tabelas alimentadas (inclusive ER Mermaid).
5. Mostre o resumo das mudanças e sugira `/commit` com tipo `docs`.
