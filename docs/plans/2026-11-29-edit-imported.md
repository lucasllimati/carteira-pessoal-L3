# Editar e excluir lançamentos e proventos vindos de arquivo

## Pedido

"Quero poder editar o lançamento manual ou de arquivos importados, podendo ajustar o arquivo." (28/11/2026)

## Como está hoje

- **Manuais:** lançamentos e proventos feitos à mão podem ser editados e excluídos.
- **Importados:** os que vieram de arquivo (Excel de Negociação ou Movimentação da B3, modelo CSV) só saem desfazendo a importação inteira (409 "Lançamentos importados só saem desfazendo a importação"). Depois deste plano, negociação, provento e evento (2026-12-23, abaixo) saem um a um; só a renda fixa importada segue assim.
- **Importar de novo:** não duplica, pela `dedupe_key` de cada linha e pelo hash do arquivo.

## Desenho

### Editar uma linha importada

- **A linha continua sendo do arquivo:**
  - mesmo `id`, `import_id` e `dedupe_key`;
  - só os campos mudam;
  - ganha `edited_at`.
- **Por que manter a chave:** importar de novo o mesmo arquivo, ou outro que tenha a mesma linha, reconhece a linha como já existente e **não traz de volta a versão errada**.
- **Desfazer a importação** apaga também as linhas editadas, porque elas vieram daquele arquivo. A tela avisa isso no desfazer.
- **Valem as mesmas regras do manual:**
  - trava da pessoa;
  - limites de valor e data;
  - ledger revalidado (uma venda maior que a posição desfaz tudo);
  - auditoria sem valores ("ITSA4 compra em 05/01/2026 editada (arquivo)").

### Excluir uma linha importada

- **A linha sai** e a chave fica lembrada em `import_exclusions` (por carteira e tipo: lançamento ou provento). Importar de novo, ou outro arquivo com a mesma linha, não a traz de volta.
- **Desfazer a importação:** não restaura a linha excluída, que já tinha saído.
- **O que guarda:** só a chave (hash), sem valores. Entra na exportação LGPD e sai com a carteira ou a conta.

### Proventos importados

As mesmas regras: editar mantém a chave e marca `edited_at`; excluir lembra a chave. Um provento real editado continua substituindo o estimado (origem `import`).

- **Manual:** o provento manual também passa a ser editável no lugar (mesmo id), e ganha a chave dos campos novos: importar depois o mesmo provento não duplica.
- **Estimado** (`auto`): não se edita (409); exclui-se ou lança-se o valor recebido.
- **Troca de código** (ADR 0013): ao corrigir, um código do mesmo papel mantém o código original da linha; outro código vale como digitado.

### O que fica de fora

Eventos corporativos importados (desdobro, bonificação) e investimentos por valor seguem como estão: o pedido foi sobre lançamentos e proventos.

## Dados

- **Migração 0019:**
  - `trades.edited_at` e `income_events.edited_at` (`TIMESTAMPTZ`, nulo);
  - tabela `import_exclusions` (`user_id`, `portfolio_id`, `kind` em `trade`, `income` ou, desde a migração 0063, `event`; `dedupe_key`), único por `(portfolio_id, kind, dedupe_key)`, com FK composta para a carteira em cascata.
- **Importação:** `existing_keys` dos lançamentos e dos proventos passa a incluir as chaves excluídas. Assim a importação as pula sem mudar o resto do fluxo.
- **Exportação v14:** `edited_at` em cada linha e as exclusões (tipo e chave).

## Telas

- **Lançamentos:** "Editar" e "Excluir" também nas linhas do arquivo, com o aviso "veio de NOME_DO_ARQUIVO; desfazer a importação apaga a linha editada". A linha editada mostra o selo "editado".
- **Proventos:** "Editar" passa a existir para todos (hoje só excluir) e vale também para os importados, com o mesmo aviso e o mesmo selo.

## Verificação

- Testes de rota:
  - editar e excluir importado;
  - reimportar não duplica nem traz de volta;
  - desfazer apaga o editado;
  - venda maior que a posição recusa e nada grava;
  - isolamento entre pessoas e carteiras.
- Vitest da lógica de formulário onde houver.
- Playwright: editar uma linha de um CSV importado e reimportar.
- Revisões `code-reviewer` e `security-auditor`.

## Decisões tomadas na implementação (29/11/2026)

- **Data corrigida de uma liquidação** (extrato de Movimentação): passa a valer como data do pregão (`is_settlement_date` vira `false`).
- **Outra fonte com a mesma operação:** a exclusão lembra a chave da linha; uma fonte diferente (Excel de Negociação depois do extrato) ainda pode trazer a mesma operação pela comparação entre fontes. Fica registrado como limite, e o aviso da tela fala em "reimportar este arquivo". Já uma linha **corrigida** não é sobrescrita pela outra fonte (a comparação ainda evita a duplicata).
- **Teto:** no máximo 100 mil linhas excluídas por pessoa (422).
- **Ocultar valores:** com o olho fechado, editar pede para mostrar os valores antes.
- **Desfazer a importação** apaga as linhas corrigidas dela e mantém as chaves excluídas.
- **Eventos da B3 (2026-12-23):** o evento importado (desdobro, grupamento, bonificação, subscrição) também sai um a um (`DELETE /corporate-events/{id}`, antes 409). A chave fica em `import_exclusions` (`kind` `event`, migração 0063) e conta no teto de 100 mil exclusões; importar de novo, ou outro arquivo com o mesmo evento, não o traz de volta, e "Trazer de volta" o devolve (no arquivo já importado, só ele entra). O evento de que uma venda posterior depende segue 409.
- **Limite dos eventos (2026-12-23):** desde 2026-12-24 o evento do extrato é comparado com o lançado à mão ao importar (ADR 0031), mas não em "Trazer de volta": ali a pessoa escolheu a linha. Se a pessoa exclui o evento do arquivo, lança o mesmo à mão e depois usa "Trazer de volta", o evento entra em dobro; a nota de confirmação diz como trazer de volta e que o custo informado se perde, para evitar o caso.
