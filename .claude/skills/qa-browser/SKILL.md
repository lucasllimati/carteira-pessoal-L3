---
name: qa-browser
description: Sobe o ambiente de QA local (Postgres de demonstração, API e build de produção da web, sem ler o .env) e roda roteiros Playwright + axe em 1366 e 390 px com pessoa sintética. Use para conferir uma tela no navegador, tirar prints para revisão de design ou validar uma fase antes do PR.
---

# QA no navegador

Tudo roda contra um banco descartável, com chave mestra de demonstração e pessoas
sintéticas. **Nunca** use o banco nem o `.env` de verdade.

## 1. Subir

Pré-requisito: o Docker ligado. Se estiver parado ou pausado, avise a pessoa e não ligue por conta própria.

```bash
Q=.claude/skills/qa-browser/scripts/qa.sh
bash $Q db       # Postgres em 127.0.0.1:55432 + migrações (idempotente)
bash $Q build    # build da web apontando para a API de QA (refaça após mudar a web)
```

Depois, **em segundo plano** (Bash com `run_in_background`):

```bash
bash $Q api      # API em 127.0.0.1:8005
bash $Q web      # web em 127.0.0.1:3029
```

`bash $Q status` mostra o que está de pé e `bash $Q stop` derruba API e web.
As portas mudam por `QA_API_PORT`, `QA_WEB_PORT` e `QA_DB_PORT`. CDI e IPCA do Banco Central ficam desligados; para testá-los, suba a API com `BENCHMARKS_ENABLED=true bash $Q api` (só o código da série e as datas saem). Os arquivos (chave
de demonstração) ficam em `QA_DIR`, que por padrão é `$TMPDIR/carteira-qa`.

Mudou só a API? Reinicie `api`. Mudou a web? `stop`, `build`, e suba `web` de novo.

Para testar à mão com uma carteira grande e antiga (todas as classes, cripto em dólar, ganhos e perdas, eventos, proventos por cota desde 2019, cadastro dos ativos): `uv run python scripts/demo_portfolio.py` com API e web de pé; entra com `demo@exemplo.com` e a senha impressa. Para a mesma carteira dentro da conta de alguém, como carteira a mais: `--minha-conta --email <e-mail>` (a pessoa digita a senha; nunca rode por ela).

## 2. Roteiro

Para ver todas as telas de uma vez, use `python .claude/skills/qa-browser/scripts/screens.py PASTA` (ou `--only carteira,metas`), com a pessoa de demonstração carregada. Ele fotografa em 1366 e 390 px e mede tempo, salto ao carregar, altura, axe, alvos pequenos e erros em `PASTA/resumo.md`. Respostas 429 vêm de abrir várias telas juntas com a mesma pessoa; confira a tela sozinha antes de tratar como defeito.

Escreva o roteiro na pasta temporária da sessão, **não** no repo, usando `scripts/qa_kit.py`
(o exemplo de uso está no topo do arquivo). Padrões que já se provaram:

- Duas larguras sempre: 1366 e 390; em cada uma, `axe` e `no_overflow` nas telas tocadas.
- Monte os dados pela API (`qa.api(ctx, "POST", "/finance/accounts", {...})`) e use a tela só para o que está sendo testado.
- Localize por papel e nome acessível; restrinja a `page.locator("main")` quando o cabeçalho
  tiver um botão de mesmo nome (ex.: "Conta"); em formulários use
  `get_by_role("combobox", name=..., exact=True)`.
- Para conferir valores, use `qa.soft(nome, lambda: expect(regiao).to_contain_text("R$ 1.234,56"))`:
  espera os dados chegarem e normaliza o espaço especial que o `Intl` põe depois do "R$".
  `inner_text()` logo depois de abrir a tela costuma ler o esqueleto de carregamento.
- `qa.check(nome, ok=..., detail=...)` pede `ok` nomeado.
- Arquivos de exemplo: só os sintéticos de `apps/api/tests/fixtures/`.
- Tire prints (`qa.shot`) e **olhe** para eles antes de declarar a tela pronta.

Rode com um Python que tenha o Playwright (`python -m playwright --version`), com
`PYTHONIOENCODING=utf-8`, e termine com `sys.exit(qa.summary())`, que imprime `n/n OK`.

## 3. Entregar

Registre o resultado (`n/n OK`, larguras, axe) na tabela de verificação do PR.
