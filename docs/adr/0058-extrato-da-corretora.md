# 0058. Extrato da corretora: categoria sozinha e ligação com os proventos

- **Status:** aceito
- **Data:** 2026-12-29

## Contexto

Com a corretora ligada pelo Open Finance, os proventos chegam como lançamentos ("Rendimentos de Clientes HGLG11 S/ 100") sem categoria e sem ligação com a tela de Proventos. A pessoa não via, por ativo, o que era esperado e o que caiu de verdade. E o dinheiro que só passa pela corretora (TED, compra e venda) parecia receita ou gasto.

## Decisão

1. **Ler o texto do extrato:** provento (ativo, tipo e quantidade), reembolso de ação alugada (pelo código ISIN), taxa do aluguel, compra e venda, e dinheiro da própria pessoa. O que não é reconhecido fica como está.
2. **Categoria sozinha, na chegada:** o que é renda vai para Rendimentos, com subcategoria. Compra e venda, TED e Pix vão para "Movimento da corretora", fora dos totais, e só em conta de corretora. Regra ou escolha da pessoa vale mais. O que já estava no app só muda no botão "Organizar".
3. **A conferência mora em Proventos**, e não em Finanças: esperado, caiu e diferença por provento, por mês. O par é por ativo, tipo e dias em volta; o valor igual vem primeiro.
4. **Lançar depende do OK**, num clique para todos. O que falta entra; o estimado dá lugar ao valor que caiu, com a data com que ele tinha. Um valor já lançado e diferente só é mostrado.
5. **O que não caiu:** provento de Proventos sem crédito no extrato, com 5 dias de folga e só desde o primeiro provento lido no extrato.

## Alternativas

| Alternativa                        | Por que não                                                                                 |
| ---------------------------------- | ------------------------------------------------------------------------------------------- |
| Lançar sozinho na leitura do banco | Repetiria com o Excel da B3, importado antes ou depois.                                     |
| Uma tela à parte                   | Mais um lugar para olhar; a pergunta "quanto ganhei" já é de Proventos.                     |
| Guardar a ligação no banco         | Exigiria migração, e ficaria velha quando o provento mudasse. Ela é refeita a cada leitura. |

## Consequências

- Sem migração e sem dado novo para fora do computador.
- Textos de outra corretora podem não ser reconhecidos; entram conforme aparecem.
- Provento pago em outra corretora aparece como "Não caiu", e a tela avisa.
