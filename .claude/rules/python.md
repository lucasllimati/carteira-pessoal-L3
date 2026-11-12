---
paths:
  - "apps/api/**/*.py"
---

# Python

## Estrutura
- Dependência só aponta para dentro: `api` → `application` → `domain`; `adapters` implementa portas do domínio. `domain` nunca importa `adapters`, `api`, SQLAlchemy, FastAPI ou httpx.
- Um módulo por conceito (`domain/portfolio/position.py`), não `utils.py`/`helpers.py`.
- Imports absolutos (`from carteira.domain...`); relativos são proibidos pelo ruff.

## Tipagem
- `mypy --strict` passa sem `# type: ignore`; se inevitável, `# type: ignore[codigo]` + comentário com motivo.
- Entidades de domínio: `@dataclass(frozen=True, slots=True)`; DTOs de API: Pydantic v2.
- IDs com `NewType` (`UserId`, `AssetId`) para não trocar parâmetros.
- Enums como `StrEnum` (classe de ativo, tipo de lançamento, moeda).
- Nunca `Any` em assinatura pública; use `Protocol` para portas.

## Dinheiro e datas
- Ver `.claude/rules/money-and-dates.md` (vale para todo cálculo).

## Erros
- Exceções de domínio herdam de `carteira.domain.errors.DomainError`; nunca `raise Exception`.
- Não capture `Exception` genérico, exceto na borda (handler HTTP, job) com log e re-raise/resposta.
- Mensagem de erro para o usuário em pt-BR; mensagem técnica/log em inglês.
- Nunca inclua PII ou valores em mensagens de exceção que vão para o cliente.

## Logging
- `logger = logging.getLogger(__name__)`; nunca `print`.
- Placeholders lazy: `logger.info("imported %s rows", n)`, nunca f-string.
- Nunca logar: CPF, número de conta/cartão, tokens, senha, payload de importação, valores por usuário.
- Logar sempre: `user_id`, `source`, `import_id`, contagens, duração.

## Estilo
- Funções puras no domínio; I/O só em `adapters`.
- Função > 40 linhas ou > 3 níveis de indentação: quebrar.
- Docstring só onde o "porquê" não é óbvio (regra fiscal: citar a fonte legal).
- Nada de código comentado; nada de TODO sem issue.
