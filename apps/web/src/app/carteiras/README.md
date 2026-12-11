# `app/carteiras`

Tela **Carteiras** (ADR 0009): a pessoa cria, renomeia, usa, torna principal e apaga as próprias carteiras.

| Arquivo | Papel |
| --- | --- |
| `page.tsx` | Rota `/carteiras` (só com sessão; título "Carteiras"). |
| `portfolios-view.tsx` | `PortfoliosView`: lista as carteiras (marca "Principal · imposto", "Em uso" e o número de ativos) com **Usar**, **Renomear** (no lugar), **Tornar principal** e **Apagar** (a principal não). Trocar a principal e apagar pedem confirmação num diálogo que explica o efeito: o imposto e a reserva passam a usar a nova principal; apagar leva tudo da carteira e não dá para desfazer. Criar carteira no fim (até 10). Resultado anunciado numa região `role="status"` e erros em `role="alert"`. Apagar a carteira em uso volta para a principal. Apagar pede a senha (e o código, com o 2FA ligado) no próprio diálogo, que só fecha quando forem aceitos. Trocar a principal fixa antes a carteira em uso (a aba não pula para a nova principal). "Usar" tem o nome no rótulo acessível. Padrão visual (2026-12-11): botões pelas constantes de `components/ui.ts` (mesma altura lado a lado), títulos `font-display text-lg` e cartões sem borda. |
