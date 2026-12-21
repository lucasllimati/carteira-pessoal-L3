# 0029. Proventos de direitos e recibos agrupados com o ativo principal

- **Status:** Aceito
- **Data:** 2026-12-19
- **Decisores:** dono do projeto (pedido de 2026-12-19: HGLG11 com HGLG12, 13 e 14 juntos nos proventos; "faça conforme você sugeriu")

## Contexto

- Numa subscrição, o FII ou a ação negocia por um tempo com outro código: direito (HGLG12, PETR1/PETR2) e depois recibo (HGLG13, PETR9/PETR10), até virar o papel de sempre.
- O recibo recebe rendimentos. O extrato de Movimentação da B3 os traz com o código do recibo, e eles entravam como provento de outro ativo: separados no ranking, sem classe (ficavam em "Outros") e fora do yield on cost do FII.
- A troca de código (ADR 0013) não serve: ela junta tudo como se fosse um papel só, inclusive posição, preço médio e IR, e o recibo é outro ativo até a conversão.

## Decisão

- **Agrupar só a visão dos proventos.** O direito ou recibo conta com o principal no ranking, no yield on cost, na análise (por ativo, classe, setor e filtro) e no resultado com proventos da posição. Extrato, posição, preço médio, IR e IRPF continuam com o código original, como a B3 informa.
- **Automático, pela raiz do código** (`domain/asset_group.py`): os finais 1 e 9 vão para 3, 2 e 10 vão para 4, e 12 a 15 vão para 11, quando esse código existe na carteira. Sem ele, o código vai para o único da mesma raiz que não é direito ou recibo. Com dois ou mais candidatos, fica separado.
- **À mão, no Cadastro** ("Proventos agrupados"): a pessoa agrupa o que a regra não pega ou deixa um código separado. A escolha é da pessoa e vale em todas as carteiras dela, na tabela `asset_groups` (migração 0057; código apontando para si mesmo = separado). Cadeias feitas à mão são recusadas; com o automático, vale o fim da cadeia.
- **Detalhe por código:** o ranking mostra quanto cada código pagou desde o início ("Inclui HGLG13 (R$ 8,40)"), e a análise mostra o mesmo no período.
- **Bazin continua por código:** a sugestão de preço teto é por cota, e somar o provento do recibo à cota do principal a inflaria.
- A posição dos direitos e recibos (receber, exercer, vender, converter) fica para um passo seguinte, com o extrato de Movimentação.

## Alternativas consideradas

| Alternativa | Por que não |
| --- | --- |
| Usar a troca de código (ADR 0013) | Junta posição, preço médio e IR; o recibo é outro ativo até a conversão, e a troca alteraria o ledger. |
| Só o agrupamento à mão | A pessoa teria de descobrir e cadastrar cada subscrição; a regra pela raiz resolve o caso comum sozinha. |
| Somar também no extrato e no IRPF | O informe da B3 e a declaração usam o código original; mudar ali desalinha a conferência. |

## Consequências

- **Positivas:** o rendimento do recibo aparece com o FII sem configurar nada e sem mexer no ledger; desfazer é apagar a escolha.
- **Negativas / custos:** uma ação com final 1, 2, 9 ou 10 que não seja direito ou recibo seria agrupada por engano; a pessoa a separa no Cadastro. O yield on cost do grupo usa só o custo do principal (o custo do recibo entra quando ele vira o papel).
- **Revisar quando:** a carteira passar a guardar a posição dos direitos e recibos, ou a B3 mudar a convenção dos finais.

## Atualização de 21/12/2026

O agrupamento também vale na tela do ativo: o histórico e o cartão de proventos do principal incluem o rendimento dos códigos ligados, marcado como "Rendimento de subscrição (HGLG13)". A conferência de quantidade do provento de um recibo ou direito usa os recibos que a pessoa tinha (posição de direitos, ADR 0030), não o ledger, então o pro rata pago antes da conversão não vira aviso. Continua valendo: cada código segue separado no extrato, na posição, no IR e no IRPF.
