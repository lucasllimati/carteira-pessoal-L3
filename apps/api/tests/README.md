# apps/api/tests: testes da API

| Arquivo | O que verifica |
|---|---|
| `test_health.py` | `GET /health` responde 200 com `status: ok`; `/docs`, `/redoc` e `/openapi.json` respondem em `local` e dão 404 em staging/prod |
| `test_config.py` | Em staging/prod, `Settings` rejeita chave mestra ausente/curta/não-base64, segredo de sessão curto e senha de banco vazia; em `local` aceita segredos vazios |
| `test_logging.py` | `redact()` mascara CPF, CNPJ e números de cartão e preserva valores comuns; o traceback de exceções e os loggers do uvicorn saem redigidos |
| `conftest.py` | Fixtures: PostgreSQL real via testcontainers (sobe uma vez por sessão, só se algum teste pedir; aplica as migrações; esvazia as tabelas após cada teste) e o cliente `api` ligado a esse banco. Sem Docker, os testes de integração são pulados. |
| `core` | `test_security.py` (Argon2id, política de senha, tokens de sessão) e `test_throttle.py` (contagem antes da verificação, teto de chaves, limite por chave, tudo-ou-nada sem gravar quando alguma chave estourou) |
| `application` | `test_dedupe.py`: chaves de deduplicação determinísticas, ocorrência repetida no mesmo arquivo, decimais equivalentes |
| `adapters` | Conectores: `test_base.py` (datas e números), `test_template_csv.py` (formatos BR/internacional, codificações, erros por linha) `test_b3_negociacao.py` (planilhas B3 sintéticas geradas no teste, fracionário, arquivo corrompido) e `persistence/test_migrations.py` (downgrade e upgrade completos), `test_hardening.py` (arquivos hostis: zip bomb, XML malformado, DTD, limite de linhas, números absurdos, campo CSV gigante, tickers inválidos, `defusedxml` ativo) |
| `adapters/market_data` | `test_yahoo.py`: provedor de cotações com transporte HTTP simulado (sufixo `.SA`, exterior, falhas por ativo, ticker inválido nunca requisitado, cache com expiração/limite e cache de falhas, resposta grande ou declarada grande, respostas hostis: NaN, Infinity, preço negativo/gigante, horário inválido, JSON aninhado; cookies nunca devolvidos; limite de tickers; prazo total) |
| `api` | `test_account.py` (LGPD: exportação completa e sem segredos (nem o hash do token), decimais sem expoente, só a sessão em uso marcada, só do próprio usuário; sair dos outros dispositivos exige a senha, mantém a sessão atual e não toca na de outra pessoa; as duas rotas com senha dividem um limite por usuário que um flood de logins não zera; apagar conta exige senha e `APAGAR`, limita tentativas, apaga tudo em cascata, encerra todas as sessões e não toca nos dados de outra pessoa; 401 sem login e 403 sem header anti-CSRF), `test_database_down.py` (banco parado → 503 em segundos com mensagem clara; cadastro inválido recusado sem tocar no banco; host padrão IPv4), `test_auth.py` (cadastro, cookie HttpOnly/SameSite, e-mail duplicado, senha fraca, mensagem única no login, logout invalida o token, 429 após 5 falhas, anti-CSRF, cadastro fechado em prod e só a primeira conta sem a flag, bloqueio por e-mail+IP, spraying por IP, limite de hashes simultâneos → 503, cookie Secure atrás de https, e-mail com caracteres de controle, IP bloqueado não cria chave nova) e `test_imports.py` (importação salva, arquivo repetido, sobreposição, importação inválida desfeita, **isolamento entre usuários**, desfazer importação, 401 sem login, cotações exigem anti-CSRF, 6.500 lançamentos em lotes, valores além das colunas → 422). Rotas e middleware: `test_body_limit.py` (413 antes do parse, por `Content-Length` e por stream) e `test_portfolio_preview.py` (resposta com strings decimais, resumo por moeda, cotações só com opt-in e com provedor falso, anti-CSRF (header obrigatório, `cross-site` recusado), erro de montagem → 422, pesos de alocação e patrimônio estimado, erros 413/415/422, modelo CSV, Excel B3 e rota desligada em staging/prod) |
| `domain` | Testes do domínio (espelham `src/carteira/domain`): `test_calendar.py` (`YearMonth`: navegação entre anos, último dia, validação), `test_classes.py` (sugestão de classe por ticker e moeda, classes por moeda), `test_rebalance.py` (plano de aporte: déficits, centavos exatos, metas inválidas; propriedades com hypothesis), `test_history.py` (aportes, vendas pelo líquido, valor aplicado, meses vazios, moedas separadas, `replay` igual ao `build_portfolio`), `test_income.py` (proventos: validação, por mês, por ativo, janela de 12 meses e yield on cost), `test_money.py` (aritmética e validações de `Money`), `test_ledger.py` (validações de `Trade`/`Split`, conversão de `side`, datas), `test_position.py` (compra, venda, reabertura, desdobramento/grupamento 3:1, data-ex, day trade recusado, moedas, contexto decimal, imutabilidade, mensagens sem valores) e `test_valuation.py` (valor de mercado, resultado e percentual, sem cotação, moeda divergente, custo zero, alocação por moeda com valor de mercado ou custo) e `test_position_properties.py` (invariantes com hypothesis sobre sequências de compras, vendas e eventos) |

## Organização

- Subpastas **espelham** `src/carteira/` (`tests/domain/...`, `tests/api/...`) e não precisam de README próprio; o comportamento está documentado no README da pasta de código correspondente.
- `fixtures/<fonte>/`: golden files **sintéticos ou anonimizados** dos parsers (entrada + `*.expected.json`).
- Marcadores: `@pytest.mark.fiscal` (casos de `docs/fiscal/casos/`) e `@pytest.mark.integration` (PostgreSQL real via testcontainers).

## Rodar

```bash
uv run pytest                 # tudo, com warnings tratados como erro
uv run pytest -m fiscal       # só casos fiscais
uv run pytest --cov           # com cobertura (mínimo 80%; domínio fiscal 95%)
```

Regras completas: `.claude/rules/testing.md`.
