# Revisão geral (2026-12-04): UX e dados

Feita com os agentes `ux-ui-reviewer` e `data-engineer`, só leitura do código (nada medido
nem visto em tela real). Veredito: base sólida (isolamento, estados, ocultar valores);
pesam a chegada a Finanças no celular e leituras do histórico inteiro.

| #   | Quem  | Gravidade | Achado                                                                                    | Esforço | Estado                                                  |
| --- | ----- | --------- | ----------------------------------------------------------------------------------------- | ------- | ------------------------------------------------------- |
| 1   | UX    | alta      | O "+" do celular não levava a gasto nem a extrato de Finanças                             | M       | feito                                                   |
| 2   | UX    | alta      | Aba de Finanças sem link direto; recarregar voltava ao Resumo                             | P/M     | feito                                                   |
| 3   | UX    | alta      | Visão geral mostra saldo de cartão sem vencimento nem atalho para pagar                   | M       | feito                                                   |
| 4   | UX    | média     | Oito abas em duas ou três linhas no celular, com alvo pequeno                             | M       | feito                                                   |
| 5   | UX    | média     | Depois de importar não há "ver lançamentos" do mês importado                              | M       | feito                                                   |
| 6   | UX    | média     | Calendário aperta em 360 px; tabela por categoria perde o nome ao rolar                   | P/M     | parcial (coluna fixa)                                   |
| 7   | UX    | média     | Lista de lançamentos vazia não separa "sem conta", "mês vazio" e "filtro"                 | P       | feito                                                   |
| 8   | UX    | média     | "Lançamentos" e "Importar" nomeiam coisas da bolsa e do banco                             | P       | feito                                                   |
| 9   | Dados | média     | `backup-check` não conta tabelas de Finanças nem metas                                    | P       | feito                                                   |
| 10  | Dados | média     | Fatura e limite releem todo o histórico do cartão                                         | M       | feito                                                   |
| 11  | Dados | média     | Criar, editar e testar regra decifram todos os lançamentos                                | M       | aceito: o texto é cifrado, casar a regra exige decifrar |
| 12  | Dados | média     | Desfazer importação não reverte o saldo informado pelo banco                              | M       | feito                                                   |
| 13  | Dados | baixa     | `payment_account_id` sem FK; N+1 por cartão na previsão; falta medir índice por categoria | P       | feito                                                   |

Próximo sugerido: 12 (correto antes de bonito), 3, 9, 4.

Item 13 (05/12/2026): FK composta na migração 0031 e uma consulta só para todos os cartões.
O índice por categoria foi medido num banco descartável, com cinco pessoas sintéticas no teto
de 50 mil lançamentos cada: listar uma categoria de uma pessoa levou cerca de 10 ms, e a
conferência da chave ao apagar uma categoria, 9 ms. Não compensa mais um índice em cada
importação; medir de novo se o teto subir.
