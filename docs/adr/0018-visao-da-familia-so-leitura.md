# 0018. Visão da família: acesso só de leitura a uma carteira, por rota própria

- **Status:** Aceito
- **Data:** 2026-12-05
- **Decisores:** dono do projeto

## Contexto

O pedido original inclui a família ver carteiras. O isolamento entre pessoas (todo dado filtrado por `user_id` da sessão, recurso alheio = 404) é a principal defesa do app e não pode enfraquecer. O dono decidiu: escolher **qual carteira** e **qual conta** vê; só leitura; só investimentos e proventos; Finanças fora; revogável; todo acesso registrado.

## Decisão

- Tabela `portfolio_shares` (dono, carteira, quem vê, cotações permitidas, última abertura), com FK composta até a carteira e cascata na exclusão da carteira ou de qualquer das contas.
- **Rota própria de leitura** (`GET /shared/{id}`), que monta repositórios do dono presos à carteira compartilhada e só chama leituras. As rotas normais continuam recusando carteira de outra pessoa.
- Uma abertura = um pedido = um registro na auditoria do dono (e-mail abreviado), gravado antes de montar a resposta. Teto de 100 aberturas por dia por acesso e 500 por dono; uma por pessoa de cada vez.
- Dar acesso pede a senha (e o código do 2FA) pelo limitador de reautenticação; a conta que vai ver precisa existir. Um limitador próprio, que não zera no sucesso (5 pedidos em 15 min), e o teto de 10 acessos por dia seguram a descoberta de e-mails e a escrita na atividade de outra conta.
- Cotações só se o dono permitir, porque saem os códigos dos ativos dele.
- A resposta tem campos declarados um a um: posições (quantidade, preço médio, valor, peso, proventos), investimentos por valor (nome, classe, saldo e data) e proventos. Vendas realizadas, instituição, aportes e resgates, preço teto, metas e nomes de arquivos não saem.

## Alternativas consideradas

| Alternativa                                                                         | Por que não                                                                                                                                |
| ----------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| Aceitar a carteira compartilhada no header `X-Carteira-Portfolio` das rotas normais | Cada rota, inclusive as de escrita, passaria a precisar lembrar que a carteira pode ser alheia. Um esquecimento vira escrita ou vazamento. |
| Visão consolidada somando a família                                                 | Mistura patrimônios e imposto; o dono preferiu compartilhar uma carteira escolhida.                                                        |
| Convite por e-mail pendente, sem conta                                              | O app não envia e-mail nem confirma endereços: um erro de digitação daria acesso a quem se cadastrasse depois.                             |
| Link público com token                                                              | Quem tiver o link vê; não há como saber quem abriu.                                                                                        |

## Consequências

- **Positivas:** nenhuma rota de escrita muda; a superfície nova cabe em um arquivo; o dono vê quem abriu e tira o acesso na hora.
- **Negativas / custos:** quem dá acesso descobre se um e-mail tem conta neste app (limitado pela senha, pelo limitador próprio e pelo teto diário); telas novas de leitura não aparecem sozinhas na visão; registros de abertura aparecem entre as atividades recentes da conta.
- **Revisar quando:** a família pedir para editar ou ver Finanças; ou o cadastro passar a ser aberto. O consolidado veio na ADR 0021.
