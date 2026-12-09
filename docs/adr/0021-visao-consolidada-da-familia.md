# 0021. Visão consolidada da família: soma do seu patrimônio com o que compartilharam com você

- **Status:** Aceito
- **Data:** 2026-12-09
- **Decisores:** dono do projeto (item do roadmap "sem depender do dono")

## Contexto

A ADR 0018 deixou a família ver uma carteira de cada vez e anotou como gatilho de revisão
"a família pedir para ver o consolidado". O roadmap passou a pedir a visão consolidada:
quanto a família tem, em reais, por pessoa e por classe, sem enfraquecer o isolamento.

## Decisão

- **Rota própria de leitura** `GET /family/overview` (`api/routes/family.py`), ao lado da
  `/shared/{id}` e com as mesmas defesas: anti-CSRF, `no-store`, uma leitura por pessoa de
  cada vez (a mesma trava).
- **Só o que já foi compartilhado entra.** A permissão é o acesso da ADR 0018; não há
  permissão nova. `?share=<id>` escolhe quais somar; um id que não é acesso recebido por
  quem pede (alheio, dado, revogado ou inventado) = 404. Até 20 carteiras alheias por soma.
- **Auditoria antes da leitura.** Cada carteira alheia somada vira um registro
  `share.viewed` na conta do dono ("… na visão consolidada"), numa transação própria e
  com os tetos diários da ADR 0018 (o teto por acesso soma as aberturas das duas telas).
  A que bateu o teto fica fora da soma e a tela avisa. Cada pessoa soma até 20 vezes por
  dia (`family.summed` na atividade dela), para não gastar sozinha o teto dos donos.
- **Revogar tira na hora.** Nada é guardado: a soma é calculada a cada pedido, e cada
  acesso é conferido de novo na leitura (se saiu depois do registro, sai da soma).
- **Da carteira alheia saem só somas por classe e moeda**, o nome da carteira e o e-mail
  de quem compartilhou (completo, como na lista de recebidas). Nada de códigos, quantidades,
  preço médio, vendas, instituição ou metas. Cotações só onde o dono permitiu (e a pessoa
  pediu), num pedido só ao provedor com os códigos permitidos; sem elas, vale o custo.
  Carteira alheia que não dá para somar (valor fora do aceito) fica fora e a tela avisa.
- **O que soma:** posições (mercado ou custo) e investimentos por valor com saldo, reserva
  incluída. Da pessoa entram todas as carteiras dela. Finanças (contas e cartões) ficam
  fora dos dois lados, como na ADR 0018.
- **Câmbio na tela**, pela PTAX de venda (ADR 0016); sem ela, o dólar fica fora e a tela
  diz quanto. A soma só carrega quando a pessoa clica em "Somar" (cada carga audita).

## Alternativas consideradas

| Alternativa                            | Por que não                                                                                     |
| -------------------------------------- | ----------------------------------------------------------------------------------------------- |
| Permissão separada para entrar na soma | A soma mostra menos que a visão de uma carteira (só classes); uma segunda chave só complicaria. |
| Guardar a soma (tabela ou cache)       | Revogar teria de apagar cópias; calcular a cada pedido garante que o acesso tirado sai na hora. |
| Somar Finanças                         | A ADR 0018 deixa Finanças fora do compartilhamento.                                             |
| Converter o dólar na API               | O resto do app converte na tela (ADR 0016); manter um lugar só.                                 |

## Consequências

- **Positivas:** visão da família sem rota de escrita nova e sem dado alheio guardado.
- **Negativas / custos:** cada soma escreve um registro por carteira alheia na conta do
  dono; um pedido lê vários ledgers (limitado a 20 alheias e pela trava por pessoa).
- **Revisar quando:** a família pedir Finanças na soma ou a evolução do patrimônio da família.
