# 0009. Várias carteiras por pessoa, com o imposto só na principal

- **Status:** Aceito
- **Data:** 2026-11-22
- **Decisores:** dono do projeto. Pediu: "quero fazer tipo o que tem na investor10, lá após logar você pode fazer N carteiras" e "o IR deve ser feito somente na carteira principal, talvez criar uma flag que só pode estar atrelada a uma carteira por usuário; as outras seriam mais simplificadas, só para acompanhar o valor, alerta, simulação".

## Contexto

Até aqui cada pessoa tinha uma carteira só, implícita: todo dado de investimento era filtrado por `user_id`.
- O dono quer carteiras de acompanhamento e simulação ao lado da carteira real.
- O imposto de renda (ADR 0007) só faz sentido sobre o que a pessoa de fato tem e vende.
- São 68 consultas por `user_id` nos repositórios, e o isolamento entre pessoas (recurso alheio = 404) não pode enfraquecer.

## Decisão

- **Dado por carteira.** Uma tabela `portfolios` passa a ser dona dos dados de investimento:
  - importações, lançamentos, proventos, eventos corporativos;
  - renda fixa e outros, com os movimentos;
  - metas por classe, preço teto e metas por ativo.
- **Dado por pessoa.** Ficam com a pessoa:
  - a classe de cada ativo;
  - a lista de acompanhamento;
  - a meta da reserva;
  - o prejuízo inicial do IR;
  - a auditoria, as sessões e o 2FA.
- **Repositório amarrado à carteira.** Os repositórios de dado por carteira nascem com `portfolio_id`.
  - Toda consulta filtra por `user_id` **e** `portfolio_id`; todo insert grava a carteira.
  - Os casos de uso não mudam de assinatura.
  - `portfolio_id=None` vale a pessoa inteira, só para ler: exportação LGPD.
- **FK composta** `(user_id, portfolio_id) → portfolios(user_id, id)` em todas essas tabelas. O banco recusa uma linha que aponte para a carteira de outra pessoa, mesmo com bug na aplicação.
- **Chaves de deduplicação por carteira** (`uq_<tabela>__portfolio_id_dedupe_key`, hash do arquivo, produto da B3). O mesmo extrato entra em duas carteiras; duas vezes na mesma, não.
- **Uma principal por pessoa:**
  - índice único parcial `uq_portfolios__user_id_main` em `(user_id) WHERE is_main`;
  - a principal nasce com a pessoa;
  - a migração 0010 cria a principal de cada pessoa existente e põe todo o histórico nela;
  - trocar a principal desliga a atual e só depois liga a nova, na mesma transação e com a pessoa travada (o índice parcial não é adiável, e um `UPDATE` único falharia conforme a ordem das linhas).
- **Carteira ativa pelo header** `X-Carteira-Portfolio`.
  - A dependência `current_portfolio` só aceita uma carteira da pessoa da sessão.
  - Formato inválido, carteira apagada ou de outra pessoa dão o mesmo 404.
  - Sem o header, vale a principal (clientes antigos continuam funcionando).
- **Imposto e reserva sempre na principal** (`main_portfolio`), seja qual for a carteira ativa.

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| Passar `portfolio_id` em cada chamada dos casos de uso e dos repositórios | Mudaria centenas de assinaturas para o mesmo efeito; um esquecimento vazaria dados entre carteiras sem erro de tipo. Com o repositório amarrado, esquecer é impossível. |
| Carteira como "usuário filho" (uma conta por carteira) | Misturaria autenticação com organização de dados; classe do ativo, lista de acompanhamento e prejuízo do IR são da pessoa, não da carteira. |
| Esquema ou banco por carteira | Custo operacional (migrações, conexões) desproporcional para um app familiar. |
| Carteira ativa guardada no servidor (na sessão) | Duas abas não poderiam olhar carteiras diferentes; o header deixa a escolha no cliente, e o servidor só confere. |
| IR somando todas as carteiras | As carteiras de acompanhamento e simulação não são patrimônio real; somar daria DARF errado. |

## Consequências

- **Positivas:**
  - cada pessoa pode ter carteiras de acompanhamento e simulação sem mexer no IR;
  - o isolamento ganhou uma camada no banco (FK composta);
  - os testes antigos continuaram verdes sem o header.
- **Negativas / custos:**
  - os tetos por conta (50 mil lançamentos etc.) passam a valer por carteira, então uma pessoa pode ter até 10 vezes mais; por isso o limite é de 10 carteiras;
  - o downgrade da 0010/0011 só roda com uma carteira por pessoa, porque juntaria carteiras;
  - mudar a classe de um ativo vale para todas as carteiras da pessoa.
- **Revisar quando:**
  - houver visão consolidada de todas as carteiras;
  - houver compartilhamento de carteira entre pessoas da família;
  - for preciso mover lançamentos entre carteiras.
