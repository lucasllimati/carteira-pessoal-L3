---
name: pii-handling
description: Como identificar, cifrar, mascarar e apagar dados pessoais e financeiros sensíveis (CPF, contas, cartões, tokens de conectores, arquivos importados) conforme LGPD. Use ao criar tabela/campo com dado pessoal, ao logar, ao exportar/apagar dados de um usuário ou ao integrar serviço externo.
---

# Dados pessoais e sensíveis

1. Classifique o dado com `references/classificacao.md` (P0 a P3).
2. P0/P1: cifrar campo com AES-256-GCM via `carteira.core.crypto` (envelope: chave do usuário cifrada pela chave mestra). Para busca exata, guardar também HMAC do valor normalizado.
3. Nunca logar P0/P1; o `PiiRedactingFilter` é rede de segurança, não licença.
4. Exibição: mascarar (`***.456.789-**`, `**** 1234`).
5. Saída para terceiros (Pluggy, LLM): só com opt-in do usuário, mínimo necessário, registrado em `docs/security/threat-model.md`.
6. LGPD: todo dado novo precisa entrar na exportação (`export_user_data`) e na exclusão (`delete_user_data`); adicione teste.
7. Fixtures: siga a checklist de anonimização da skill `new-connector`.
