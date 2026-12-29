# 0026. Finanças para a família: só totais, com permissão própria em cada acesso

- **Status:** Aceito (amplia a 0018)
- **Data:** 2026-12-15
- **Decisores:** dono do projeto

## Contexto

A ADR 0018 deixou Finanças fora do compartilhamento e pôs como gatilho de revisão a família pedir para ver. Em 15/12/2026 o dono decidiu que pode ver. Finanças é o dado mais íntimo do app (onde a pessoa gasta), é da pessoa e não de uma carteira, e as descrições ficam cifradas.

## Decisão

- **Permissão separada** em cada acesso: `portfolio_shares.allow_finance`, desligada por padrão. Os acessos que já existiam continuam mostrando só a carteira. Para mudar, o dono tira o acesso e dá de novo, com a senha (e o código do 2FA).
- **Rota própria de leitura** `GET /shared/{id}/finance?month=`, com as defesas da `/shared/{id}`: quem vê vem da sessão, acesso sem a permissão = 404, anti-CSRF, `no-store`, uma leitura por pessoa de cada vez, abertura gravada na auditoria do dono antes da leitura. Os tetos diários somam todas as telas.
- **Só somas saem:** saldo de contas e de cartões por moeda, e, no mês pedido, receitas, gastos e o total por categoria, com o nome da categoria. Só os últimos 12 meses, limite conferido na API. Nada de lançamentos, descrições, datas, nomes de contas, bancos, etiquetas, orçamento, previsão ou comprovantes. "Para terceiros" fica fora dos gastos (D1).
- **Sem a chave de cifra:** a conta (`shared_month`) recebe só o repositório, então não tem como abrir uma descrição ou um número de conta.

## Alternativas consideradas

| Alternativa                             | Por que não                                                                                      |
| --------------------------------------- | ------------------------------------------------------------------------------------------------ |
| Liberar Finanças em todos os acessos    | Quem já vê a carteira passaria a ver os gastos sem o dono escolher.                              |
| Mostrar também os lançamentos           | Expõe onde e com quem a pessoa gasta, e exigiria abrir a chave dela no pedido de outra.          |
| Editar a permissão num acesso existente | Mais uma rota de escrita com senha para algo raro; tirar e dar de novo já resolve.               |
| Entrar na soma da família (ADR 0021)    | Aquela soma é de investimentos; contas e dívidas pedem outra tela. Fica para quando fizer falta. |

## Consequências

- **Positivas:** o casal ou a família acompanha o orçamento sem abrir a intimidade de cada compra.
- **Negativas / custos:** o nome de uma categoria criada pela pessoa aparece; a tela avisa ao dar o acesso. Cada mês aberto conta como uma abertura.
- **Risco aceito:** os totais são ao vivo e em centavos. Quem abre várias vezes pode deduzir um lançamento pela diferença, e uma categoria com um só gasto no mês mostra o valor dele. Os tetos diários e o registro de cada abertura limitam, mas não impedem.
- **Revisar quando:** a família pedir lançamentos, uma conta conjunta ou Finanças na soma.
