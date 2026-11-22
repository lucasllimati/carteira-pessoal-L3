# apps/web/src/app/reserva: Reserva de emergência (`/reserva`)

| Arquivo            | Para que serve                                                                                                                                                                               |
| ------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `page.tsx`         | Rota e título; `instant = false` porque só aparece com sessão.                                                                                                                               |
| `reserve-view.tsx` | A tela da reserva, descrita abaixo. Fora da carteira principal, mostra que a reserva fica na principal, com o botão **Usar a carteira principal**, e não lista nem cadastra nada (ADR 0009). |

## O que a tela mostra

- **Destaque:** valor da reserva (fora do patrimônio, das metas e do plano) e, com meta, a barra de progresso (`role="progressbar"`) com a % da meta, o valor da meta e quantos meses de custo a reserva cobre.
- **Indicadores:** quanto rendeu no último mês com saldo informado (com o % do mês), em 12 meses e no total, e o total aplicado.
- **Rendimento por mês:** colunas dos últimos 12 meses; meses sem saldo informado aparecem vazios ("sem saldo informado" na dica). A série "Perdeu" (abaixo do eixo) só aparece se algum mês teve perda.
- **Onde está a reserva:** os investimentos marcados, com "Atualizar saldo" (abre o mesmo detalhe de Renda fixa e outros) e "Adicionar à reserva".
- **Meta:** custo de vida por mês × meses (1 a 120; sugestões 3, 6, 9, 12 e 24), com remover.

## Como os dados entram

- Sem reserva, a tela explica o que é e oferece cadastrar uma (o formulário já vem marcado como reserva, na classe Saldo em conta) ou marcar um investimento que já existe.
- Dados de `GET /reserve` e `GET /holdings`; meta por `PUT/DELETE /reserve/goal/{moeda}`.
