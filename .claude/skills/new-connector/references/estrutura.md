# Estrutura de um conector

```
apps/api/src/carteira/adapters/connectors/<fonte>/
├── __init__.py
├── README.md          # fonte, formato, mapeamento de campos, limitações
├── schema.py          # Pydantic: linha bruta validada (o que o arquivo/API traz)
├── parser.py          # bytes/resposta → list[ParsedRow] + list[ParseError]; puro, sem I/O de banco
├── mapper.py          # ParsedRow → entidades canônicas do ledger + dedupe_key
└── connector.py       # implementa a porta Connector (fetch/parse/map); único com I/O

apps/api/tests/adapters/connectors/<fonte>/
├── test_parser.py     # golden: entrada → saída JSON esperada
├── test_mapper.py     # dedupe_key determinístico, tipos, moeda
└── test_idempotency.py  # importar 2x == 1x (integration)

apps/api/tests/fixtures/<fonte>/
├── <caso>.<ext>       # entrada sintética/anonimizada
└── <caso>.expected.json
```

## Porta (domínio)
- `Connector.parse(raw: bytes) -> ParseResult` e `Connector.source: SourceId`.
- `MarketDataProvider.quotes(tickers, start, end)`, `.income_events(...)`, `.fx_rates(...)`.

## dedupe_key
- `sha256("|".join([source, user_id, trade_date, ticker, kind, quantity, unit_price, source_ref]))`.
- Campos normalizados antes do hash (Decimal normalizado, ticker em maiúsculas, data ISO).

## Fontes previstas
- B3 Área do Investidor (XLSX: negociação, movimentação, posição), template próprio (CSV/XLSX BR e exterior), OFX bancário, nota SINACOR (PDF), Pluggy (opt-in), brapi, Yahoo/yfinance, Tesouro Transparente, BCB SGS e PTAX.
