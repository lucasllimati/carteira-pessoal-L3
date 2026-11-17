# Conector: Excel de Movimentação da B3 (proventos)

| Item | Detalhe |
|---|---|
| Fonte | Área do Investidor da B3 → Extratos → Movimentação → baixar em Excel (`.xlsx`) |
| Tipo | Arquivo enviado pela pessoa (`POST /imports`); nada sai do computador |
| O que entra | Linhas de **crédito** de Dividendo, Juros Sobre Capital Próprio e Rendimento (inclusive as variantes "- Transferido") viram `IncomeEvent` |
| O que é ignorado | Débitos, liquidações de compra e venda ("Transferência - Liquidação"), desdobramentos, bonificações, leilões de fração, empréstimos e o resto. Compras e vendas vêm do Excel de **Negociação**; lê-las daqui duplicaria a carteira |
| Detecção | `parse_file` olha o cabeçalho: ter "Entrada/Saída" e "Movimentação" = este relatório; senão, Negociação |

## Mapeamento

| Coluna da B3 | Campo |
|---|---|
| Entrada/Saída | só `Credito` entra |
| Data | `pay_date` (data do crédito) |
| Movimentação | `kind`: dividendo, `jcp` ou rendimento (pelo começo do texto, sem acento) |
| Produto | `ticker`: o código antes de " - " (`ITSA4 - ITAUSA S.A.` → `ITSA4`); precisa parecer um código de negociação (4 letras ou dígitos + 1 ou 2 dígitos ASCII) |
| Quantidade | `quantity` (opcional; "-" vira vazio) |
| Valor da Operação | `amount`, o valor creditado, em reais, com até 2 casas |

## Erros de linha

- Provento sem código de negociação (renda fixa, Tesouro): "renda fixa e Tesouro ainda não entram".
- Provento sem valor creditado, ou com mais de 2 casas decimais (só aquela linha; o resto do extrato entra).
- Arquivo hostil, sem as colunas ou corrompido: erro do arquivo inteiro, sem trechos do conteúdo (`xlsx.py`).

## Limitações

- O valor é o **informado pela B3**; o app não calcula o IR do JCP nem confere com a quantidade em carteira na data com (que o extrato não traz).
- Idempotência: arquivo repetido = "já importado"; períodos sobrepostos só acrescentam o que é novo (`dedupe_key` de data, ativo, tipo, valor e ordem de ocorrência).
- Desfazer a importação apaga os proventos dela (`ON DELETE CASCADE`).
- Testes: `tests/adapters/connectors/test_b3_movimentacao.py` e `test_xlsx_hardening.py` (planilhas sintéticas montadas no próprio teste, como no leitor de Negociação; não há arquivos em `tests/fixtures`).
- Limitação conhecida: a chave de dedupe não usa a instituição. Dois extratos separados por corretora com a mesma linha (mesmo ativo, data, tipo e valor) contam como um só; no mesmo arquivo, as duas linhas entram (ordem de ocorrência). Exporte o extrato consolidado da B3.

| Arquivo | Para que serve |
|---|---|
| `parser.py` | `parse_b3_movimentacao(conteúdo)` → `ParseResult` com `income` e `errors`. |
| `__init__.py` | Marca o pacote. |
