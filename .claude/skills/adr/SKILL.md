---
name: adr
description: Cria um Architecture Decision Record em docs/adr/ no template padrão do projeto, numerado em sequência. Use quando uma decisão de arquitetura, tecnologia, modelo de dados, segurança ou regra de negócio relevante for tomada ou revista.
---

# Novo ADR

1. Próximo número: `Glob docs/adr/*.md` e some 1 ao maior (4 dígitos).
2. Arquivo: `docs/adr/NNNN-titulo-em-kebab-case.md`, copiando `references/template.md`.
3. Preencha em pt-BR, conciso: contexto, decisão, alternativas (com motivo da rejeição), consequências.
4. Se substitui outro ADR: status `Substitui NNNN` aqui e `Substituído por NNNN` no antigo.
5. Para análise de trade-offs mais profunda, use a skill `engineering:architecture`.
6. Adicione o ADR ao índice em `docs/adr/README.md`.
