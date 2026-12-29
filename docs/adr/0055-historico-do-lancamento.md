# 0055. Histórico do lançamento por gatilho no banco

- **Status:** aceito
- **Data:** 2026-12-28

## Contexto

Um lançamento muda por muitos caminhos: a janela dele, a edição de vários, as regras, as sugestões aceitas, a importação e as ligações. O dono quer saber o que mudou e quando. A auditoria da conta diz só que algo mudou.

## Decisão

1. **Um gatilho** em `finance_transactions` escreve uma linha por campo mudado em `finance_entry_changes` (migração 0107). Nenhum caminho escapa, nem os que alteram muitos de uma vez.
2. **Dos textos cifrados** (nome, observação e descrição) só se anota que mudaram. Guardar o antigo criaria outra cópia do que a pessoa quis apagar.
3. **O app não cifra de novo um texto igual:** pareceria uma mudança. A troca da chave mestra regrava os textos com `carteira.quiet` ligado, e nada é anotado.
4. **Na leitura**, os passos do mesmo pedido viram uma linha por campo, e o que terminou igual some.

## Alternativas

| Alternativa                | Por que não                         |
| -------------------------- | ----------------------------------- |
| Anotar em cada caso de uso | São muitos, e o próximo esqueceria. |
| Eventos do SQLAlchemy      | Não veem as alterações em lote.     |

## Consequências

- Migração 0107 e exportação v84. É o primeiro gatilho do banco.
- Partes, devoluções e comprovantes têm tabelas próprias e não entram.
- O histórico começa na migração e sai com o lançamento: voltar da lixeira não o traz.
