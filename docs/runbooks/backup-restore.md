# Backup e restore

> Esqueleto: os comandos finais entram junto com o deploy da Fase 1.

## Backup (diário)
1. `pg_dump --format=custom` do banco.
2. Cifrar com `age` usando a chave pública de backup (a chave privada fica fora da máquina).
3. Copiar para um destino externo; manter 7 diários, 4 semanais e 12 mensais.

## Restore (testar todo mês)
1. Decifrar com a chave privada `age`.
2. `pg_restore` num banco temporário.
3. Rodar `uv run pytest -m integration` apontando para ele e conferir totais por usuário.
4. Registrar data e resultado do teste.

## Rotação da chave mestra
1. Gerar a nova chave; recifrar as chaves de usuário (envelope) com a nova; os dados não precisam ser recifrados.
2. Atualizar o segredo do ambiente; revogar a antiga após validação.
