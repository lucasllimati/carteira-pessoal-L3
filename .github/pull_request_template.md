## O que muda

<!-- 1-3 linhas: o quê e por quê. Link para issue/ADR se houver. -->

## Como testar

<!-- Comandos ou passos para validar. -->

## Checklist

- [ ] Testes cobrem o comportamento novo (domínio fiscal ≥ 95%)
- [ ] Endpoint novo tem teste de isolamento entre usuários
- [ ] Nenhum dado real, PII ou segredo em código, fixture ou log
- [ ] Importações continuam idempotentes (reimportar não duplica)
- [ ] Valores monetários em `Decimal`/`NUMERIC`, nunca float
- [ ] Regra fiscal nova/alterada documentada em `docs/fiscal/` com fonte legal e vigência
- [ ] `/security-check` rodado (ou não se aplica: ___)
- [ ] README da(s) pasta(s) alterada(s) atualizado (`scripts/check_docs.py` passa) e docs relacionados revisados
- [ ] ADR criado se houve decisão de arquitetura
- [ ] Nenhum achado crítico/alto de segurança em aberto (threat model atualizado se a superfície mudou)
- [ ] Telas novas: estados vazio/carregando/erro, mobile e modo "ocultar valores"
