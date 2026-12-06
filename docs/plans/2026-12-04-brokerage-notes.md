# Plano 2026-12-04: notas de corretagem e de empréstimo

Pedido do dono: ler as notas da Rico/XP para acertar o preço médio e acompanhar o aluguel
de ações, que "some da contagem" e entra na declaração. Amostras anonimizadas pelo
`scripts/anonymize_note.py` (nunca as notas reais).

| #   | Entrega                                                                                                                                                                                                                                                                                                    | Situação                                                                               |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| 1   | Leitor do texto da nota de negociação, rateio dos custos e casamento com os lançamentos (`domain/brokerage.py`, `connectors/sinacor`)                                                                                                                                                                      | feita                                                                                  |
| 2   | Importar o PDF na tela: senha usada só em memória, limites de tamanho e páginas, prévia com o casamento (a pessoa decide os ambíguos), confirmar grava as taxas nos lançamentos e pode desfazer. Pede biblioteca de PDF (ADR) e auditoria de segurança ([ADR 0017](../adr/0017-leitura-de-nota-em-pdf.md)) | feita                                                                                  |
| 3   | Notas de empréstimo: guardar contratos (papel, quantidade, início, vencimento, taxa, rendimento, IR), mostrar o que está emprestado e o rendimento do ano                                                                                                                                                  | feita (tela **Aluguel de ações**); falta confirmar com uma nota real que o resumo bate |
| 4   | IRPF do empréstimo: ações emprestadas em Bens e Direitos e o rendimento no quadro certo. Antes, fonte oficial (IN RFB 1.585/2015 e Perguntão) registrada em `docs/fiscal/`                                                                                                                                 | a fazer                                                                                |

Sobre "sumir da contagem": a importação da Movimentação da B3 já ignora a saída e a volta do
empréstimo, então a posição do app continua contando as ações emprestadas (limite conhecido:
devolução parcial; ver o README do conector).
