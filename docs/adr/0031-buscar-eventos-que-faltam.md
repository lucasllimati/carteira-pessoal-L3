# 0031. Buscar os eventos que faltam na B3 e no Yahoo

- **Status:** Aceito
- **Data:** 2026-12-24
- **Decisores:** dono do projeto. Pediu, em 24/12, uma forma de trazer bonificações, desdobros e outros eventos "de alguma outra fonte de forma oficial, mesmo se não vem no extrato da B3".

## Contexto

O evento entra hoje pelo extrato de Movimentação ou à mão. O extrato nem sempre traz a bonificação: com as ações alugadas, por exemplo, o crédito vem de outro jeito. Sem o evento, a quantidade e o preço médio ficam errados, e a venda seguinte parece maior que a posição.

Duas fontes já usadas pelo app publicam eventos:

- **B3** (a mesma rota dos proventos, ADR 0011): `stockDividends` diz o tipo certo e a data com, mas só o evento **mais recente de cada tipo**. A data-ex não vem, e o fator muda de sentido: porcentagem recebida no desdobro e na bonificação, multiplicador no grupamento.
- **Yahoo** (o mesmo endereço do histórico, ADR 0006): `events=split` cobre os anos anteriores e o exterior, com a data-ex. Só que chama tudo de "split", inclusive a bonificação e, às vezes, a cisão.

Nenhuma das duas informa o custo por ação da bonificação, que entra no preço médio.

## Decisão

- **`GET /corporate-events/search`**, só pelo clique em "Buscar eventos" (Lançamentos, Eventos). Só leitura: devolve o que falta com a conta pronta. Quem lança é a pessoa, linha a linha, pelo mesmo `POST /corporate-events` do evento à mão, com as mesmas recusas.
- **Juntar as fontes:** no mesmo ativo e sentido, com até 7 dias entre as datas-ex, é um evento só. Vale o tipo da B3 e a data-ex do Yahoo, que conta os feriados.
- **Tipo quando só o Yahoo tem o evento:** fator menor que 1 é grupamento, número inteiro é desdobro, e o resto (5%, 10%) é tratado como bonificação. A linha diz que o tipo é um palpite, e a pessoa pode trocar.
- **Em dólar** só entram fatores inteiros (2:1, 1:8) e 3:2. Os outros costumam ser cisões, que o Yahoo ajusta como se fossem desdobro.
- **Já lançado:** evento do mesmo sentido entre 7 dias antes e 45 dias depois da data-ex. Cada lançamento cobre um evento.
- **Quantidade:** a posição na véspera da data-ex vezes o fator, na ordem do motor de posição quando há mais de um no dia. Em reais, só as ações inteiras, porque a B3 leiloa a sobra; em dólar, a fração fica. Grupamento e desdobro do mesmo dia que se anulam não viram proposta.
- **O extrato que chega depois completa, não duplica:** desdobro, grupamento ou bonificação do arquivo com as mesmas ações inteiras de um evento lançado à mão, na mesma janela, é o mesmo (`stated_events`). Com o ativo em mais de uma corretora, o extrato traz uma linha por corretora, e vale a soma do dia. O evento confirmado passa a ser do arquivo, com a chave e a fração dele; data, tipo e custo seguem os da pessoa. Daí em diante excluir, corrigir e importar de novo funcionam como em qualquer linha do arquivo, e ele não casa com mais nada. Desfazer a importação devolve o que a pessoa tinha lançado (`typed_quantity`). Com quantidade diferente entram os dois, com aviso.
- **O que sai da máquina:** só códigos. As 4 letras vão para a B3, e o ticker, para o Yahoo; no máximo 100 ativos por busca, com os prazos e as travas que as duas fontes já tinham. O histórico é pedido inteiro, desde 2000, igual para todo mundo: a data da primeira compra não sai. A resposta das duas serve por 1 hora. Uma fonte que falha não derruba a outra, nem um ativo que não fecha derruba os demais, e a tela diz o que ficou sem conferir.

## Alternativas consideradas

| Alternativa                      | Por que não                                                                                                                                                    |
| -------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Lançar sozinho o que faltar      | O custo da bonificação é da pessoa, o tipo do Yahoo é palpite e a corretora pode ter creditado outra quantidade. Evento errado muda o preço médio e o imposto. |
| Só a B3                          | Perde os eventos antigos: ela publica apenas o último de cada tipo.                                                                                            |
| Só o Yahoo                       | Troca bonificação por desdobro. A bonificação tem custo por ação e o desdobro não.                                                                             |
| Avisos e fatos relevantes da CVM | São textos livres em PDF, um formato por empresa. Muito trabalho para ler mal.                                                                                 |
| Provedor pago (brapi)            | Custa por mês e precisa de um token. Fica para quando a B3 ou o Yahoo mudarem.                                                                                 |

## Consequências

- **Positivas:** o evento que o extrato não trouxe aparece com a quantidade calculada, também para ações e ETFs do exterior. Enviar o extrato depois não conta duas vezes.
- **Negativas / custos:** são rotas não documentadas, que podem mudar sem aviso; a leitura estrita transforma a mudança em aviso, e os proventos do mesmo código continuam valendo. O custo da bonificação segue manual. A bonificação paga em outro papel (ON que recebe PN) e a cisão ficam de fora.
- **Revisar quando:** a B3 passar a publicar o histórico completo ou o custo da bonificação, ou quando uma das rotas deixar de responder.
