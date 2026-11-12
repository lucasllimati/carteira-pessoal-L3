---
name: tax-rules
description: Referência das regras de imposto de renda brasileiras por classe de ativo (ações, FII, ETF, BDR, exterior, renda fixa, fundos, proventos), DARF e IRPF. Use ANTES de criar ou alterar qualquer cálculo em domain/tax, apuração mensal, DARF, relatório de IRPF (Bens e Direitos, rendimentos) ou ao responder dúvida fiscal sobre a carteira.
---

# Regras fiscais

1. Identifique a categoria afetada e leia **só** o arquivo de referência dela:
   - Renda variável Brasil (ações, FII/Fiagro, ETF, BDR, day trade): `references/renda-variavel-br.md`
   - Exterior (stocks, REITs, ETFs internacionais; Lei 14.754/2023): `references/exterior.md`
   - Renda fixa, Tesouro Direto, fundos, come-cotas: `references/renda-fixa-fundos.md`
   - Proventos (dividendos, JCP, rendimentos FII, amortização): `references/proventos.md`
   - DARF e IRPF anual (grupos/códigos de Bens e Direitos): `references/darf-irpf.md`
2. Cada regra tem um **status**: `confirmar` = ainda não validada contra a fonte oficial. Antes de implementar regra `confirmar`, valide a fonte (lei/IN/Perguntão vigente) e atualize o status e o link no arquivo.
3. Implemente conforme `.claude/rules/fiscal.md` (regra versionada por vigência, fonte no docstring).
4. Adicione caso em `docs/fiscal/casos/` e teste `@pytest.mark.fiscal`.
5. Peça revisão ao agente `tax-validator`.

Nunca invente alíquota, limite ou código. Em dúvida, registre em `docs/fiscal/duvidas.md` e pergunte ao usuário. Para decisões patrimoniais/planejamento, sugira a skill `conselho-patrimonial`.
