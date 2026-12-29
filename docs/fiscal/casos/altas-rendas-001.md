# altas-rendas-001: retenção de dividendos acima de R$ 50 mil e aviso de IRPFM (Lei 15.270/2025)

- Fonte (conferida no Planalto em 2026-12-19): [Lei 15.270/2025](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/lei/L15270.htm), que inclui na Lei 9.250/1995:
  - art. 6º-A: desde janeiro de 2026, lucros e dividendos pagos pela mesma empresa à mesma pessoa física residente **acima** de R$ 50.000,00 no mês retêm 10% **sobre o total**, sem deduções (§ 1º), somando os pagamentos do mês (§ 2º). Não fala de JCP. Ficam de fora os lucros apurados até 2025 com distribuição aprovada até 31/12/2025 (§ 3º);
  - art. 16-A: tributação mínima (IRPFM) do ano-calendário de 2026 em diante, para renda total no ano acima de R$ 600.000,00. Alíquota % = renda / 60.000 - 10, e 10% a partir de R$ 1.200.000,00 (§ 2º). Ganhos em bolsa pelo ganho líquido ficam na base (§ 1º, I); rendimentos de FII e Fiagro, LCI, LCA, CRI, CRA e LIG saem (§ 1º, II a XII). Desconta o IR do ajuste, o retido e o do art. 6º-A (§§ 3º a 5º).
- Decisão (dúvida 2; o dono delegou em 2026-12-19): **só avisos**, nunca DARF. Quem retém é a empresa; o IRPFM usa a renda inteira da pessoa, que o app não conhece; e o app não sabe se o dividendo é de lucro até 2025 aprovado até 31/12/2025.
- Empresa pagadora: sempre a raiz do código (AAAA3 e AAAA4 são a mesma empresa); o CNPJ do cadastro pode faltar num dos códigos e separar a mesma empresa em duas.
- Só proventos lançados (os estimados do anúncio da B3 ficam de fora, como no resto do IRPF, caso irpf-005), pelo ano do pagamento (regime de caixa).

## Retenção mensal

| Entrada                                                           | Esperado                                                            |
| ----------------------------------------------------------------- | ------------------------------------------------------------------- |
| AAAA paga R$ 30.000,00 em 05/03/2026 e R$ 25.000,00 em 20/03/2026 | março: total R$ 55.000,00, retenção estimada R$ 5.500,00            |
| AAAA3 e AAAA4 pagam R$ 30.000,00 cada em maio de 2026             | uma empresa: total R$ 60.000,00, retenção R$ 6.000,00               |
| Exatamente R$ 50.000,00 no mês                                    | nada (o texto diz "superior a")                                     |
| R$ 40.000,00 de AAAA e R$ 40.000,00 de BBBB no mesmo mês          | nada: cada empresa conta à parte                                    |
| R$ 90.000,00 em dezembro de 2025                                  | nada: a regra começa em 2026                                        |
| R$ 50.000,25                                                      | retenção R$ 5.000,03 (imposto para cima no meio centavo, dúvida 16) |
| JCP ou rendimento de FII acima de R$ 50 mil                       | nada: fora do art. 6º-A                                             |

## IRPFM

- Base da carteira: dividendos e JCP de ações em reais pagos no ano + ganhos em bolsa do ano (resultado positivo de cada grupo em cada mês da apuração mensal + lucro isento das ações; prejuízo não abate, porque não há fonte para isso). Rendimento de FII não entra.
- R$ 400.000,00 de dividendos + R$ 100.000,00 de JCP + R$ 150.000,00 de ganhos (e R$ 900.000,00 de FII) → base R$ 650.000,00: aviso.
- R$ 600.000,00 → sem aviso. R$ 650.000,00 → 0,8333...% (a tela mostra 0,83%). R$ 900.000,00 → 5%. R$ 1.200.000,00 e R$ 1.500.000,00 → 10%. Ano de 2025 → sem aviso.
- A alíquota pela carteira é um piso: com a renda inteira ela só sobe, até 10%. Descontam o imposto já pago e o redutor do art. 16-B; os dividendos da transição (§ 1º, XII) saem da base, e o app não os separa (a base fica maior, o lado seguro para um aviso).
- Limite: só a parte da carteira; com salário e outras rendas, o limite chega antes. A tela diz isso.

Teste: `tests/domain/tax/test_high_income.py` e `tests/application/test_high_income_alerts.py` (`@pytest.mark.fiscal`). Confira com um contador; regras podem mudar.
