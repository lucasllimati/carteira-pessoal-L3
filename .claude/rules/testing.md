---
paths:
  - "apps/api/tests/**"
  - "apps/web/**/*.test.ts"
  - "apps/web/**/*.test.tsx"
---

# Testes

## O que testar
- Domínio (PM, IR, proventos, rentabilidade, categorização): unitário + property-based (`hypothesis`). Cobertura ≥ 95% em `domain/tax`.
- Propriedades obrigatórias: importar 2x == importar 1x; vender tudo zera posição; soma de proventos por mês == total; PM nunca negativo.
- Regra fiscal: um teste por caso documentado em `docs/fiscal/casos/`, marcado `@pytest.mark.fiscal`, com a fonte no docstring.
- Parsers (OFX, B3, SINACOR, template): golden files em `tests/fixtures/<fonte>/` (entrada + saída esperada em JSON).
- Endpoint novo: teste de **isolamento entre usuários** (usuário B recebe 404 para recurso de A, nunca 403 ou dado).
- Persistência: integração com Postgres real (testcontainers), `@pytest.mark.integration`; nunca SQLite como substituto.
- Web: Vitest para lógica (`lib/`, teste ao lado do arquivo); fluxos no navegador com a skill `qa-browser` (Playwright + axe, só local, fora da CI).

## Estrutura
- Espelhar `src/`: `domain/tax/monthly.py` → `tests/domain/tax/test_tax_monthly.py`; uma linha por arquivo de teste no README de `tests/`.
- Nome: `test_<comportamento>_<condição>` (`test_sale_below_20k_is_exempt`).
- Arrange / Act / Assert separados por linha em branco; um comportamento por teste.
- Fixtures em `conftest.py` do nível mais próximo; factories (`make_trade(...)`) em vez de objetos gigantes.

## Dados
- **Somente dados sintéticos ou anonimizados.** Proibido: CPF real, nome, conta, nota de corretagem real sem anonimizar.
- CPF/CNPJ de teste: gerados válidos e marcados como fictícios.
- Datas fixas nos testes; nunca depender de `today()` (injetar `Clock`).
- Sem rede: provedores externos mockados na porta; teste de contrato do provedor separado e marcado.

## Regras
- Teste falhando antes do código (TDD) para domínio e bug fix.
- Nada de `sleep`; nada de ordem entre testes; warnings são erro.
- Não mockar o que é do domínio; mockar só portas de I/O.
