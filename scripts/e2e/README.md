# scripts/e2e: testes de ponta a ponta (Playwright)

Fluxos inteiros no navegador, do jeito que a pessoa usa: entrar, importar, ver a carteira e o DARF do mês, e a privacidade (dados separados por pessoa e "Ocultar valores"). Rodam contra o ambiente de QA do `qa.sh` (Postgres descartável, API e build de produção da web, sem ler o `.env`), sempre com pessoa sintética nova por teste e só com o CSV sintético de `apps/api/tests/fixtures/template_csv/`.

| Arquivo | Para que serve |
| --- | --- |
| `conftest.py` | Endereço do ambiente (`E2E_BASE_URL` ou `QA_WEB_PORT`, padrão `http://127.0.0.1:3029`), para cedo se ele estiver fora do ar, abre o Chrome (`E2E_BROWSER_CHANNEL`, padrão `chrome`) e cria a pessoa sintética (com ou sem sessão) e a importação do CSV pela API. |
| `test_flows.py` | Entrar (senha errada mostra o erro; a certa abre o app), importar o CSV pela tela (e de novo, sem duplicar), as posições na carteira e o DARF do ano na tela Imposto. |
| `test_privacy.py` | Privacidade: outra pessoa não vê as negociações nem as importações da primeira (lista vazia na API e nada em Posições) e recebe 404 ao tentar apagar pelo id; com "Ocultar valores", nenhum valor em reais aparece na Visão geral, Posições, Proventos, Imposto, Compras e vendas e Análise (a escolha vale depois de recarregar). |
| `pytest.ini` | Configuração própria: estes testes não entram no `uv run pytest` da raiz. |

## Como rodar

Com o Docker ligado, a partir da raiz:

```bash
Q=.claude/skills/qa-browser/scripts/qa.sh
bash $Q db && bash $Q build
bash $Q api &   # em outro terminal (ou em segundo plano)
bash $Q web &
python -m pytest scripts/e2e    # um Python com playwright e pytest
```

O Python precisa de `playwright` e `pytest` (o do sistema, por exemplo; o Chrome instalado é usado, sem baixar navegador). Sem eles: `uv run --no-project --with playwright --with pytest python -m pytest scripts/e2e`. Com outras portas: `QA_WEB_PORT=3036 python -m pytest scripts/e2e` (o build precisa ter sido feito com a mesma `QA_API_PORT`).

## O que o CSV gera

`carteira-e2e.csv`: compra de 1.500 ITSA4 a R$ 10,00 e de 10 HGLG11 a R$ 160,00 em 03/11/2026, venda de 1.000 ITSA4 a R$ 35,00 em 17/11/2026, sem custos. As vendas de ações do mês (R$ 35.000,00) passam do limite de isenção, então o lucro de R$ 25.000,00 paga 15% menos o IRRF de 0,005% sobre a venda: DARF de R$ 3.748,25 (regras em `docs/fiscal/`). Mudou o CSV ou a regra? Atualize os valores esperados em `test_flows.py`.

## Por que fora da CI

Estes testes precisam do ambiente de QA inteiro: Postgres com as migrações, a API, o build de produção da web apontando para ela e um Chrome. A CI roda só testes que sobem sozinhos (a API com testcontainers, a web com Vitest); montar tudo isso a cada push custaria minutos e traria instabilidade sem pegar nada que os testes de rota e de tela já não peguem. Por isso eles rodam na máquina, antes do PR que mexe em entrar, importar, carteira ou imposto (decisão registrada também em `docs/fluxos/README.md`).
