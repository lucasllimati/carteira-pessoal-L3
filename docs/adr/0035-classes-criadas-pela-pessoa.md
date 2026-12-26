# ADR 0035: classes criadas pela pessoa, com uma classe-base para o imposto

- **Status:** Aceito
- **Data:** 2026-12-25
- **Decisores:** dono do projeto, que escolheu "criar minhas classes" em 2026-12-25.

## Contexto

As classes são uma lista fixa (Ações, FIIs, ETFs exterior...), e o imposto, os proventos e a declaração dependem delas. Quem quer uma meta só para "Renda fixa no exterior" ou "Ouro e commodities" não tinha como: a categoria livre do cadastro agrupa um gráfico, mas não tem meta nem entra no plano de aporte.

## Decisão

- **A pessoa cria a classe** com nome, moeda e uma **classe-base**. O nome é dela; o imposto e a declaração seguem a base.
- **Pesos, metas, plano de aporte, Posições e gráficos** tratam a classe criada como uma classe à parte. O que é da base deixa de contar o que foi para a criada.
- **A base não muda depois.** Trocá-la mudaria o imposto de ativos já lançados sem a pessoa perceber. Para isso, ela apaga a classe e cria outra.
- **Apagar é seguro:** ativos e investimentos voltam para a base e a meta soma na dela, em cada carteira, então o total continua em 100%. Nenhum lançamento muda.
- As classes valem em todas as carteiras da pessoa, até 20; as metas são de cada carteira.
- Tabelas `user_custom_classes` e `custom_class_targets` (migração 0081). A classe fixa continua gravada em `asset_class`, então nenhum cálculo fiscal precisou mudar.

## Alternativas

- **Só acrescentar classes fixas:** resolveria os exemplos de hoje, e cada pedido novo viraria outra migração.
- **Dar meta à categoria do cadastro:** o ativo teria duas divisões com meta, e os totais não fechariam em 100%.
- **Classe livre sem base:** o app não saberia que imposto cobrar.

## Consequências

- Desde 2026-12-26, a Análise (evolução, de onde veio o resultado, retrato), os Proventos, as Metas e o Cadastro também separam a classe criada da base. O imposto, a declaração, a auditoria e o resumo "Sem valores" seguem a base.
- O link compartilhado mostra só a classe-base, sem o nome criado.
- Quem lê a API usa `custom_class`, quando houver, no lugar do nome da classe.
