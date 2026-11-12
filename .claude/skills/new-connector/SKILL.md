---
name: new-connector
description: Scaffold de um novo conector de dados (importação de arquivo B3/OFX/CSV/XLSX/nota de corretagem, Open Finance/Pluggy ou provedor de mercado como brapi, Yahoo, Tesouro, BCB) com parser, porta, idempotência, golden files e README. Use quando for adicionar uma nova fonte de dados ou um novo layout de arquivo.
---

# Novo conector

1. Classifique: **arquivo** (upload do usuário), **agregador** (Pluggy) ou **mercado** (cotação/índice/provento/PTAX).
2. Gere a estrutura de `references/estrutura.md` (arquivos e responsabilidades).
3. Siga `.claude/rules/pipelines.md` (raw → parsed → ledger, `dedupe_key`, recompute).
4. TDD: primeiro o golden file em `tests/fixtures/<fonte>/` com dados **sintéticos ou anonimizados** (checklist em `references/anonimizacao.md`), depois o parser.
5. Testes obrigatórios: parse do golden, reimportação idempotente, linha inválida → `import_errors`, conciliação de totais.
6. README do conector: fonte, formato, campos mapeados, limitações, como obter o arquivo (use o comando `/doc-connector`).
7. Se envia dados a terceiros: desligado por padrão e documentado em `docs/security/threat-model.md`.
