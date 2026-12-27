# 0043. Lançamento por inteiro, num pedido só

- **Status:** aceito
- **Data:** 2026-12-27

## Contexto

Dar nome, categoria, dividir, ligar uma devolução e anexar a nota eram ações separadas, em abas diferentes. Uma compra só cabia numa categoria, e um gasto pago por duas pessoas exigia ligar uma de cada vez. O dono também controla os cartões numa planilha com subcategoria, natureza e parcela, que o app não tinha.

## Decisão

1. **Uma tela e um pedido.** `GET`/`POST`/`PUT /finance/entries` leva tudo; se uma parte é recusada, nada é gravado. No lançamento do banco, data, valor, conta e texto não mudam.
2. **Partes em tabela própria** (`finance_transaction_parts`), só com o que é de outra categoria. O resto fica na categoria do lançamento, então a soma sempre fecha. A parte encolhe junto com a parte da pessoa quando o gasto é dividido.
3. **Cada pessoa com o seu valor** (`finance_receivables.share`): deixa de haver um lembrete só por gasto.
4. **Várias ligações de uma vez**, cada uma com quanto conta. A tela soma na hora; o servidor confere de novo.
5. **Subcategoria e natureza.** A natureza (essencial, estilo de vida…) é da categoria, e a subcategoria pode trocar. Gasto fixo é do lançamento e, sem escolha, vale o da subcategoria.
6. **Parcelado.** No cartão, entra a parcela da data e as próximas são projetadas como as da fatura. Fora dele, vira um recorrente com fim. Os centavos que sobram vão na 1ª.
7. **A importação reconhece o que foi digitado:** mesmo valor a até 3 dias, ou a mesma parcela com até 2% de diferença, fica de fora, com a caixa para importar assim mesmo.

## Consequências

- Migração 0091 e exportação v69. Voltar a migração apaga partes e subcategorias e deixa um lembrete por gasto (o mais antigo).
- Para ligar devoluções, o lançamento novo é salvo antes: a tela salva e continua aberta.
- Comprovante, garantia e regra vão em pedidos próprios, depois do principal. Se um falhar, a tela diz que o lançamento foi salvo e o que faltou.
