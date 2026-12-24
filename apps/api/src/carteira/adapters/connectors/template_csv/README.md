# Conector: modelo CSV próprio

Planilha simples para lançar qualquer operação, inclusive exterior (Nomad) e custos de corretagem. O modelo pode ser baixado em `GET /portfolio/template.csv` ou pela tela `/carteira`.

| Arquivo | Para que serve |
| --- | --- |
| `parser.py` | `parse_template_csv(bytes) -> ParseResult` e `TEMPLATE_HEADER`. Detecta o separador pelo cabeçalho, decodifica UTF-8 (com ou sem BOM) ou Latin-1 e converte cada linha em `Trade`. Lê até 50 mil linhas (`MAX_ROWS`); o resto do arquivo é ignorado com aviso. |

## Formato

| Coluna | Obrigatória | Exemplo | Observação |
| --- | --- | --- | --- |
| `data` | sim | `10/01/2026` ou `2026-01-10` | Data do negócio |
| `ticker` | sim | `ITSA4`, `VOO` | Maiúsculas/minúsculas tanto faz |
| `operacao` | sim | `compra`, `venda`, `C`, `V` |  |
| `quantidade` | sim | `100`, `0,5` | Aceita frações |
| `preco` | sim | `10,50` | Preço unitário |
| `custos` | não (0) | `4,90` | Corretagem + emolumentos + taxas da operação |
| `moeda` | não (BRL) | `BRL`, `USD` |  |
| `corretora` | não | `XP`, `Avenue` | Só o nome; com cara de número de conta, fica de fora |

- **Separador `;`** (padrão do Excel em português): vírgula decimal e ponto de milhar (`1.234,56`).
- **Separador `,`**: ponto decimal (`1234.56`).
- Cabeçalho sem acento ou com acento (`operação`, `preço`) funciona.
