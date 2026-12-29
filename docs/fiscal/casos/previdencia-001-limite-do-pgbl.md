# previdencia-001: limite do PGBL e tabela regressiva

- Fontes (lidas em 2026-12-27 no [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf) da Receita Federal, que cita as leis):
  - pergunta 335 (Lei 9.532/1997, art. 11): PGBL e Fapi abatem até 12% dos rendimentos que entram na base de cálculo da declaração, para quem também contribui para a previdência oficial ou já é aposentado ou pensionista;
  - pergunta 187 (Lei 11.053/2004, art. 1º): as alíquotas da tabela regressiva, o VGBL sem dedução e com imposto só sobre o rendimento, o PGBL com imposto sobre tudo, e a ficha de cada um;
  - o momento da escolha do regime (até o primeiro resgate ou benefício): Lei 14.803/2024, pela [notícia do Ministério da Fazenda](https://www.gov.br/fazenda/pt-br/composicao/orgaos/orgaos-colegiados/crsnsp/acesso-a-informacao/noticias/2024/publicada-lei-que-altera-regra-para-opcao-da-tributacao-de-beneficios-e-resgates-da-previdencia-complementar).
- **Não conferido:** o texto das leis no Planalto, que recusou a conexão em 2026-12-27 (dúvida 36).
- Vigência: contribuições e prazos desde 1º/1/2005.
- Testes: `apps/api/tests/domain/tax/test_pension.py` e `apps/api/tests/api/test_pension_routes.py`.

## Regras do cálculo

- **Conta como pago no ano** só o movimento "aporte" de um PGBL. O saldo de partida não diz quando foi pago.
- **Limite** = rendimento tributável informado × 12%, truncado no centavo, para nunca sugerir a mais. O rendimento não é guardado.
- **Faixa** de cada aporte pelo tempo desde a data dele: "inferior ou igual a 2 anos" inclui o dia em que completa 2 anos; a queda é no dia seguinte.
- **Depois de um resgate** ou na tabela progressiva, o app não mostra as faixas: não sabe de quais aportes o resgate saiu.
- O app **não** calcula o imposto do resgate.

## Entrada e esperado (sintéticos)

| Rendimento tributável                     | PGBL pago no ano | Limite       | Ainda cabe  | Passou  |
| ----------------------------------------- | ---------------- | ------------ | ----------- | ------- |
| R$ 100.000,00 (exemplo 1 da pergunta 335) | R$ 10.000,00     | R$ 12.000,00 | R$ 2.000,00 | R$ 0,00 |
| R$ 100.000,00                             | R$ 12.000,01     | R$ 12.000,00 | R$ 0,00     | R$ 0,01 |
| R$ 100,09                                 | R$ 0,00          | R$ 12,01     | R$ 12,01    | R$ 0,00 |

| Aporte em  | Em 15/12/2026  | Alíquota |
| ---------- | -------------- | -------- |
| 15/12/2024 | 2 anos exatos  | 35%      |
| 14/12/2024 | mais de 2 anos | 30%      |
| 14/12/2022 | mais de 4      | 25%      |
| 14/12/2020 | mais de 6      | 20%      |
| 14/12/2018 | mais de 8      | 15%      |
| 14/12/2016 | mais de 10     | 10%      |

- Confira com um contador; regras podem mudar.
