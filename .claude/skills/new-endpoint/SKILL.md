---
name: new-endpoint
description: Cria um endpoint da API FastAPI com schema Pydantic, caso de uso, autorização por usuário, teste de isolamento entre usuários e atualização do cliente tipado do frontend. Use ao adicionar ou alterar qualquer rota HTTP.
---

# Novo endpoint

1. Rota em `apps/api/src/carteira/api/routes/<recurso>.py`; schemas em `api/schemas/<recurso>.py` (entrada e saída separados, valores monetários como `str`).
2. Dependência `current_user` obrigatória; `user_id` vem da sessão, nunca do request.
3. Lógica no caso de uso (`application/`), não na rota. Rota só valida, chama e mapeia erro → HTTP.
4. Erros: `DomainError` → 4xx com mensagem pt-BR; recurso de outro usuário → 404.
5. Testes (TDD) em `tests/api/test_<recurso>.py`:
   - caminho feliz;
   - validação (422);
   - **isolamento**: usuário B não lê/altera/apaga recurso de A (404);
   - sem autenticação → 401.
6. Mutação: proteção CSRF e, se aplicável, rate limit. Efeito colateral é POST/PUT/PATCH/DELETE, nunca GET; `tests/test_csrf_coverage.py` reprova mutação sem o header `x-carteira-client`.
7. Cliente na área certa de `apps/web/src/lib/api/`. Schema novo ou mudado: `uv run python scripts/api_schema.py` e `npx vitest run src/lib/api` (em `apps/web`), que compara os tipos da web com a API.
8. Rode `/security-check` se a rota recebe upload, arquivo ou dado sensível.
