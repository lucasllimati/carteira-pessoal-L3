# 0044. Regras e sugestões que aprendem

- **Status:** aceito
- **Data:** 2026-12-27

## Contexto

A regra só punha a categoria, uma por vez. O dono tem numa planilha a lista de palavras-chave e o histórico das compras com categoria, subcategoria, loja e parcela, e não havia como trazer nenhum dos dois. Escolhas repetidas à mão não ensinavam nada ao app.

## Decisão

1. **O app faz sozinho só o que é certo.** Ao importar, o que nenhuma regra pegou ganha a categoria que a pessoa sempre escolheu à mão naquele lugar: pelo menos 2 vezes em 24 meses, sempre igual. Uma escolha diferente já basta para o app parar. Categoria fora dos totais e "Reembolsos" nunca entram sozinhas. Fica marcada (`category_source = "auto"`), com desfazer.
2. **A regra também preenche** nome, subcategoria, etiquetas e conferido, só no que está em branco. O que a pessoa escreveu não muda.
3. **Tabela colada** da planilha, com prévia linha a linha. Texto que já tem regra fica como está.
4. **Regra que envelheceu:** quando a escolha da pessoa difere da regra, a tela oferece mudar a regra em vez de criar outra. Nada muda sem o toque dela.
5. **Soma de devoluções:** até 3 entradas que fecham um gasto ao centavo. É só pergunta; o "Sim" liga todas ou nenhuma.
6. **Planilha própria** pela importação que já existe, com 5 colunas a mais. Mesmo dia e valor em outro tipo de arquivo é a mesma compra: não entra de novo e só ganha o que faltava.

## Consequências

- Migração 0092 e exportação v70.
- Duas compras iguais no mesmo dia, uma em cada tipo de arquivo, parecem a mesma. A prévia mostra o par e há a caixa para importar assim mesmo.
- O limite de somas é 3 entradas entre as 20 mais próximas, para a conta não crescer demais.
