---
name: data-doc
description: Gera ou atualiza documentação de dados em Markdown, como o dicionário de dados (tabelas, colunas, tipos, classificação PII) e o diagrama ER em Mermaid, e o README de conectores/importações. Use após criar/alterar tabelas, ao documentar um conector ou quando pedirem dicionário de dados.
---

# Documentação de dados

1. Fonte da verdade: modelos SQLAlchemy em `adapters/persistence/models.py` (use Grep/Glob; não leia o projeto inteiro).
2. Dicionário: um arquivo por domínio em `docs/data/<dominio>.md` no formato de `references/template-dicionario.md`.
3. ER: bloco Mermaid `erDiagram` no topo do arquivo do domínio; só tabelas do domínio + FKs para fora.
4. Valide o Mermaid com a skill `mermaid-validator` (drillspark) se disponível.
5. Conector: README no diretório do conector (fonte, formato, mapeamento campo a campo, limitações, como obter o arquivo).
6. Classificação PII de cada coluna conforme a skill `pii-handling`.
