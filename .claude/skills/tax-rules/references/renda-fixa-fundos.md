# Renda fixa, Tesouro Direto e fundos

Status: tabela regressiva, IOF e letras de crédito **confirmados em 2026-12-19** no Planalto (caso rf-001, ADR 0027); Bens e Direitos: decisão do dono; fundos: `confirmar`.

## Tabela regressiva (CDB, Tesouro Direto, debêntures comuns, fundos de longo prazo no resgate)
| Prazo da aplicação | Alíquota |
| --- | --- |
| até 180 dias | 22,5% |
| 181 a 360 dias | 20% |
| 361 a 720 dias | 17,5% |
| acima de 720 dias | 15% |

- Fonte: Lei 11.033/2004, art. 1º, I a IV; prazo desde a data da aplicação (§ 1º, II, "b"). Status: **confirmado em 2026-12-19**.
- Retido na fonte; o sistema só **estima** o líquido na tela (`domain/tax/fixed_income.py`), não gera DARF.
- IOF antes de 30 dias, limitado ao percentual do rendimento da tabela anexa do Decreto 6.306/2007 (art. 32): 96% no 1º dia até 3% no 29º; alíquota zero para LCA, CRA e CRI (art. 32, § 2º, V e VI). Status: **confirmado em 2026-12-19**.
- LCI, LCA, CRI e CRA de pessoa física: isentos se emitidos **e** integralizados até 31/12/2026, mesmo vendidos depois (Lei 11.033/2004, art. 3º, II e IV; Lei 15.588/2026, art. 38). Status: **confirmado em 2026-12-19**.
- LCI, LCA, CRI, CRA e LIG integralizados a partir de 1º/1/2027: **5% na fonte** (Lei 15.588/2026, art. 36 e art. 40, IV). Status: **confirmado em 2026-12-19**.
- LIG de pessoa física residente até 2026: isenta (Lei 13.097/2015, art. 90, I). Status: **confirmado em 2026-12-19**.
- Dúvida 31 (decidida em 2026-12-19): renovação ou repactuação depois de 2026 = aplicação nova, 5%; IOF de LCI e LIG fora da conta (carência costuma passar de 30 dias; sem fonte conferida para a carência).
- Debêntures incentivadas: não conferido. Status: confirmar.
- Tesouro Direto: custódia B3 e IR na fonte; preço/PU diário do Tesouro Transparente.

## Bens e Direitos
- Renda fixa e Tesouro: valor aplicado em 31/12 (custo, sem o rendimento; resgate parcial abate o custo proporcional), com aviso de conferir no informe. Decisão do dono, dúvida 11 (caso irpf-007). Status: **decisão do dono**.

## Fundos
- Come-cotas em maio e novembro (15% longo prazo / 20% curto prazo); ajuste no resgate. Status: confirmar.
- Fundos de ações: 15% no resgate, sem come-cotas. Status: confirmar.
- Previdência (PGBL/VGBL), desde 27/12/2026 (caso `previdencia-001`): limite de 12% do PGBL e faixas da tabela regressiva, em `domain/tax/pension.py`. Fonte: Perguntas e Respostas IRPF 2026, perguntas 187 e 335. O imposto do resgate não é calculado.

## Fontes a consultar
- Lei 11.033/2004 (art. 1º); IN RFB 1.585/2015; regras do Tesouro Direto; normas recentes sobre fundos (Lei 14.754/2023 para fundos fechados).
