# rf-002: comparador de renda fixa e CDB equivalente

- Fontes: as mesmas do [rf-001](rf-001-liquido-estimado.md) (Leis 11.033/2004, 13.097/2015 e 15.588/2026; Decreto 6.306/2007). Nenhuma alíquota nova.
- Vigência: a do rf-001, pela data do resgate; nas letras, também pela data da aplicação.
- Testes: `apps/api/tests/application/test_fixed_income_compare.py` e `apps/api/tests/api/test_fixed_income_routes.py` (`test_compare_*`).

## Regras do cálculo

- **Uma aplicação só**, feita hoje e resgatada inteira na data escolhida (até 40 anos). Bruto pela curva (ADR 0020), com as premissas de hoje até o fim.
- **CDB, RDB, LC, debênture comum e Tesouro:** tabela regressiva, com IOF antes de 30 dias.
- **LCI, LCA, CRI, CRA e LIG:** a tributação `flat` do rf-001. Como a aplicação é hoje, a data decide: até 31/12/2026, isenta; de 2027 em diante, 5%. A tela não oferece "isento" à parte. Título antigo comprado no secundário depois de 2026 segue isento (rf-001) e aqui apareceria com 5%.
- **Líquido ao ano:** `(líquido ÷ aplicado) ^ (252 ÷ dias úteis) − 1`.
- **CDB equivalente:** o % do CDI de um CDB que deixaria o mesmo líquido na mesma data:
  1. rendimento bruto do CDB = rendimento líquido da opção ÷ ((1 − limite do IOF) × (1 − alíquota da tabela no prazo));
  2. fator do dia = (1 + rendimento bruto ÷ aplicado) ^ (1 ÷ dias úteis);
  3. % do CDI = (fator do dia − 1) ÷ (CDI do dia pela premissa).
- As duas taxas são calculadas sobre R$ 1 milhão, para o centavo de um valor pequeno não mudar o percentual.
- **Outras datas** (`days`, até 40): o líquido de cada opção como se o resgate fosse em cada uma, pela mesma conta. Servem ao gráfico e à tabela de prazos.
- **Cenário** (`rates_shift` e `ipca_shift`, até 20 pontos): somado ao ano ao CDI e à Selic, e ao IPCA, de hoje até o resgate; a premissa nunca fica abaixo de zero. Nenhuma regra de imposto muda.
- **Fora da conta:** taxa de custódia da B3 no Tesouro, preço de mercado no resgate antecipado, carência, cupom semestral e o IOF de LCI e LIG antes de 30 dias (rf-001). A tela avisa de todos.
- **Prazo de poucos dias:** o CDB equivalente parte de IOF e IR já em centavos; com um dia útil, a diferença pode chegar a 0,06 ponto do CDI.

## Entrada e esperado (sintéticos)

R$ 10.000,00, com CDI de 14,90% ao ano.

| Aplicação e resgate | Opção | Bruto | IR | Líquido | Líquido ao ano | CDB equivalente |
| --- | --- | --- | --- | --- | --- | --- |
| 16/11/2026 a 16/11/2028 (731 dias, 499 úteis) | CDB 100% do CDI | R$ 13.165,68 | R$ 474,85 (15%) | R$ 12.690,83 | 12,79% | 100,00% do CDI |
| 16/11/2026 a 16/11/2028 | LCI 90% do CDI | R$ 12.808,61 | R$ 0,00 (isenta) | R$ 12.808,61 | 13,32% | 103,81% do CDI |
| 04/01/2027 a 04/01/2028 (365 dias, 251 úteis) | CDB 100% do CDI | R$ 11.483,67 | R$ 259,64 (17,5%) | R$ 11.224,03 | 12,29% | 100,00% do CDI |
| 04/01/2027 a 04/01/2028 | LCI 90% do CDI | R$ 11.325,94 | R$ 66,30 (5%) | R$ 11.259,64 | 12,65% | 102,71% do CDI |

- Conferência da segunda linha: 2.808,61 ÷ 0,85 = 3.304,25 de rendimento bruto num CDB; 1,330425 ^ (1 ÷ 499) − 1 = 0,05723% ao dia; o CDI do dia é 1,149 ^ (1 ÷ 252) − 1 = 0,05513%; 0,05723 ÷ 0,05513 = 103,81%.
- Confira com um contador; regras podem mudar.
