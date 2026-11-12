# Regras fiscais

Documentação de referência do motor de IR. A referência de trabalho resumida fica na skill `.claude/skills/tax-rules/`.

- `casos/`: um arquivo por caso de teste fiscal (entrada, cálculo passo a passo, resultado esperado, fonte legal). Cada caso tem um teste `@pytest.mark.fiscal`.
- `duvidas.md`: interpretações em aberto que precisam de decisão do usuário ou de um contador.

## Formato de um caso (`casos/<categoria>-<nnn>-<slug>.md`)

```markdown
# acoes-001: Venda abaixo de R$ 20 mil é isenta
- Fonte: Lei 11.033/2004, art. 3º, I (link)
- Vigência aplicável: ...
## Entrada
| data | operação | ativo | qtd | preço | custos |
## Cálculo
1. ...
## Esperado
- IR devido: R$ 0,00 · prejuízo acumulado: ...
```
