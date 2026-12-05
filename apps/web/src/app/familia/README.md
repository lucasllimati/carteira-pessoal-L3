# apps/web/src/app/familia: Família (`/familia`)

Compartilhar uma carteira, só para ver, com outra conta do app (ADR 0018).

| Arquivo                | Para que serve                                                                                                                                                                                                                   |
| ---------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `page.tsx`             | A rota.                                                                                                                                                                                                                          |
| `family-view.tsx`      | Compartilhadas com você (ver ou sair), quem vê as suas (com a última abertura e tirar o acesso, em dois cliques) e estados de carregando, vazio e erro.                                                                          |
| `share-form.tsx`       | Dar acesso: carteira, e-mail da conta, permitir cotações (desligado por padrão), senha e, com 2FA, o código.                                                                                                                     |
| `shared-portfolio.tsx` | A carteira de outra pessoa, só leitura: resumo por moeda, ativos por classe, ativos, renda fixa e outros, proventos por mês e os últimos recebidos. Cotações só se permitidas, com um botão próprio; respeita "ocultar valores". |
