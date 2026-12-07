# Classificação de dados

| Nível | Exemplos | Armazenamento | Log | Exibição |
| --- | --- | --- | --- | --- |
| P0 segredo | Senha, segredo TOTP, tokens/credenciais de conector, chave mestra | Hash Argon2id (senha) ou AES-GCM; chave mestra só em env | Nunca | Nunca |
| P1 identificador | CPF, nº de conta/agência, nº de cartão, código de cliente na corretora, arquivos importados | AES-GCM por usuário + HMAC para busca | Nunca | Mascarado |
| P2 financeiro | Valores, posições, transações, proventos, IR | Claro no banco (disco cifrado), isolado por `user_id` | Só agregados sem valor | Normal, com modo "ocultar valores" |
| P3 público | Ticker, CNPJ de fundo/empresa, cotações, índices, PTAX | Claro, tabela global | Livre | Livre |

- E-mail do usuário: P1 para log, claro no banco (necessário para login).
- Descrição de transação bancária: P2, mas pode conter nome de pessoa (PIX): nunca enviar a LLM sem opt-in.
