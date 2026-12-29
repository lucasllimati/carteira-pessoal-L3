# O que mais dá para automatizar (2026-12-27)

Pergunta do dono em 2026-12-27: "o que mais dá para automatizar e melhorar o meu fluxo?". Já feito no mesmo pedido: eventos da B3 com preço oficial e busca diária ([ADR 0048](../adr/0048-precos-oficiais-dos-eventos.md)) e a pergunta do empréstimo de ações.

**Esforço:** P (até meio dia), M (um PR), G (vários PRs). O dono pediu todas em 2026-12-27; L1 a L6 estão prontas ([ADR 0049](../adr/0049-rotina-automatica.md)). No L1, falta ele rodar `pnpm backup:setup`.

| #   | Ideia                                             | Hoje                                                          | Como ficaria                                                                         | Esf. |
| --- | ------------------------------------------------- | ------------------------------------------------------------- | ------------------------------------------------------------------------------------ | ---- |
| L1  | **Backup sozinho**                                | Não configurado: só a cópia manual                            | Todo dia, cifrado, em outro disco ou na nuvem. O comando já existe; falta configurar | P    |
| L2  | **Proventos da B3 sozinhos**                      | Botão em Proventos                                            | A mesma busca diária dos eventos; o estimado já é marcado como tal                   | P    |
| L3  | **Uma lista só de pendências**                    | Espalhadas entre Posições, Finanças, Eventos e "Tudo em dia?" | Uma tela com tudo o que espera resposta, com o botão ao lado                         | M    |
| L4  | **Lembrete do extrato da B3**                     | A pessoa lembra de baixar                                     | Aviso no começo do mês, já com o período que falta                                   | P    |
| L5  | **Pasta de notas e extratos**                     | Um envio por vez na tela                                      | O app vê os arquivos novos de uma pasta do computador e deixa a prévia pronta        | M    |
| L6  | **Empréstimo que volta sem a linha "Empréstimo"** | A volta entra como compra quando a saída veio sem preço       | A mesma pergunta do par igual; exige guardar a linha de saída na importação          | M    |
