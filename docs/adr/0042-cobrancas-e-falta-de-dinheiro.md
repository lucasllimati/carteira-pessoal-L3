# 0042. Cobranças que insistem e aviso de falta de dinheiro

- **Status:** aceito
- **Data:** 2026-12-26

## Contexto

O dono paga contas de outras pessoas e fica sem dinheiro. O lembrete de cobrar saía uma vez e sumia, e nada avisava que a conta ia zerar antes do próximo salário.

## Decisão

1. **O lembrete repete toda semana** a partir do dia marcado, até receber, adiar ou desistir.
2. **Desistir é uma resposta.** No gasto dividido, a parte que não voltou vira gasto da pessoa (`own_share`): é o que de fato aconteceu. O avulso só sai da lista. Desfazer devolve tudo.
3. **O pagamento é reconhecido, não ligado sozinho.** Todas as palavras do nome de quem deve precisam estar no texto do banco, com valor até o que falta. O OK é da pessoa.
4. **Nome, valor e data no aviso só por opção**, desligada de fábrica, porque o aviso aparece com a tela bloqueada. O texto fica cifrado em `phone_notices.detail`, e desligar apaga o que já estava gravado. Muda a regra do ADR 0038 ("sem conteúdo") só para quem escolhe; o push segue vazio.
5. **A previsão dos próximos dias só usa o que tem dia e valor:** recorrentes em aberto, faturas e lançamentos futuros. O dinheiro que os outros devem nunca entra na conta, só na lista do que resolveria. O gasto do dia a dia também fica fora, e a tela diz isso.

## Consequências

- Migração 0090 e exportação v68.
- Quem deve com apelido diferente do nome do banco não é reconhecido: liga-se à mão.
- Sem recorrentes cadastrados, o aviso de falta de dinheiro só conhece as faturas.
