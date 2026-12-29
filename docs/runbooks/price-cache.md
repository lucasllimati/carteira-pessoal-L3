# Cache de preços públicos: aquecer, apagar e rebuscar um ativo

**Quando usar:**

- Os fechamentos de um ativo no cache global (`price_history`) estão errados. Por exemplo: um desdobramento não desfeito, o código de um ativo reaproveitado por outra empresa ou um dado ruim do provedor.
- A série da Análise mostra um salto que os lançamentos não explicam.
- Antes de liberar a instalação para alguém (ou depois de apagar um ativo): aquecer o cache para a primeira tela não esperar a busca desde 2000.

O cache não tem dado pessoal (ADR 0006): apagar um ativo só faz a próxima visita com cotações buscar a série de novo, desde 2000.

## Pré-requisitos

- Acesso ao banco da instalação (`psql` no contêiner do Postgres).
- O código e a moeda do ativo (ex.: `ITSA4`, `BRL`).

## Passos

1. Confira o que está guardado:
   ```sql
   SELECT covered_from, covered_until FROM price_coverage
   WHERE ticker = 'ITSA4' AND currency = 'BRL';

   SELECT price_date, close FROM price_history
   WHERE ticker = 'ITSA4' AND currency = 'BRL'
   ORDER BY price_date DESC
   LIMIT 20;
   ```
2. Apague os preços e a cobertura numa transação só:
   ```sql
   BEGIN;
   DELETE FROM price_history WHERE ticker = 'ITSA4' AND currency = 'BRL';
   DELETE FROM price_coverage WHERE ticker = 'ITSA4' AND currency = 'BRL';
   COMMIT;
   ```
3. Busque a série de novo. Pode ser pelo comando (abaixo) ou abrindo a Análise com as cotações ligadas.

## Aquecer o cache

```bash
uv run python -m carteira.admin warm-prices ITSA4 PETR4 BOVA11
uv run python -m carteira.admin warm-prices AAPL VOO --currency USD
```

- Só os códigos digitados vão ao Yahoo. O comando não lê a carteira de ninguém.
- Cada ativo é gravado e confirmado na hora. Rodar de novo pede só o que falta.
- A saída diz, por código, quantos fechamentos ficaram guardados e até que dia. "sem fechamentos (confira o código)" quer dizer que o provedor não respondeu ou que o código está errado; nada fica marcado, e a próxima tentativa pede de novo.

## Como verificar

- `price_coverage` volta a ter a linha do ativo, começando em `2000-01-01`.
- Os fechamentos de antes e de depois do desdobramento estão no preço da época: o valor de mercado não cai pela metade na data do evento.
