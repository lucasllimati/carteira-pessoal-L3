# irpf-001: Códigos de Bens e Direitos dos ativos de bolsa

- Fonte: Ajuda do programa IRPF 2026 (tabela de códigos de Bens e Direitos e de rendimentos); [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf)
- Vigência aplicável: Tabela do programa IRPF 2026 (ano-calendário 2025). Para anos seguintes vale até a Receita publicar a nova, com aviso; para anos anteriores, sem código (tabelas antigas não conferidas).
- Teste: `apps/api/tests/domain/tax/test_irpf.py`::test_assets_traded_in_brazil_use_the_2026_program_codes

## Entrada

| classe |     |     |     |
| ------ | --- | --- | --- |
| ação   | BDR | FII | ETF |

## Cálculo

1. Ações 03.01; BDR 04.04; FII 07.03 (Fiagro 07.02); ETF de renda variável 07.06 (renda fixa 07.08).

## Esperado

- Código igual ao da tabela oficial; ano sem tabela conferida = nenhum código.
