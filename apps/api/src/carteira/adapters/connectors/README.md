# carteira.adapters.connectors: leitores de arquivos e integrações

Transformam arquivos e respostas externas em lançamentos do ledger (`Trade`). Não gravam nada: devolvem um `ParseResult`.

| Item | Para que serve |
|---|---|
| `base.py` | Tipos comuns: `ParseResult` (lançamentos + erros), `ParseError` (linha 1 = cabeçalho, 0 = arquivo inteiro) e `RowError`. Funções de leitura tolerantes ao formato brasileiro: `parse_date` (DD/MM/AAAA ou AAAA-MM-DD), `parse_decimal` ("R$", milhar, vírgula decimal; float de célula convertido pela menor representação decimal), `parse_side` (compra/venda, C/V), `parse_ticker` (1 a 12 caracteres: letras, números, ponto ou hífen) e `normalize_label` (sem acentos/maiúsculas). Números com mais de 20 dígitos significativos ou ordem de grandeza acima de 10^15 são recusados. |
| `template_csv` | Modelo CSV próprio, BR e exterior ([README](template_csv/README.md)). |
| `b3_negociacao` | Excel "Negociação" da Área do Investidor B3 ([README](b3_negociacao/README.md)). |

## Regras

- Uma linha inválida vira `ParseError` com o número da linha e mensagem em pt-BR; as demais linhas continuam.
- Problema estrutural (arquivo vazio/corrompido, coluna obrigatória ausente) devolve só o erro, sem lançamentos.
- Arquivo hostil (corrompido, XML malformado, DTD, zip bomb, campos gigantes) vira erro genérico de arquivo, nunca exceção 500, e a mensagem nunca repete trechos do conteúdo.
- Nunca logar conteúdo do arquivo. Fixtures de teste sempre sintéticas.
- Próximos conectores (ADR 0002): OFX, notas SINACOR, extrato Nomad, Pluggy. Use a skill `new-connector`.
