# Regras fiscais

Documentação de referência do motor de IR. A referência de trabalho resumida fica na skill `.claude/skills/tax-rules/`.

- `casos/`: um arquivo por caso de teste fiscal (entrada, cálculo passo a passo, resultado esperado, fonte legal). Cada caso tem um teste `@pytest.mark.fiscal`. Índice em [casos/README.md](casos/README.md).
- O motor fica em `apps/api/src/carteira/domain/tax/` (regras versionadas com fonte; ADR 0007). Fontes validadas em 20/11/2026: Leis 11.033/2004, 8.668/1993, 9.430/1996 e 9.250/1995, IN RFB 1.585/2015, Perguntão IRPF 2026 e Ajuda do programa IRPF 2026.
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
