# 0030. Posição de direitos e recibos de subscrição, fora do ledger

- **Status:** Aceito
- **Data:** 2026-12-20
- **Decisores:** dono do projeto (pedido de 2026-12-19: "com a posição dos direitos e recibos também"; "faça conforme você sugeriu")

## Contexto

- Numa subscrição, a pessoa recebe direitos (HGLG12, ABCB1), pode comprar, vender ou exercer esses direitos, e o exercício vira recibo (HGLG13, ABCB9) até a conversão no papel de sempre ("Atualização" no código principal).
- O extrato de Movimentação da B3 traz essas linhas, mas a importação as pulava ("Direitos e recibos de subscrição"). A pessoa não via quantos direitos ou recibos tinha nem o que aconteceu com eles.
- O extrato não traz o preço de subscrição pago no exercício, e a venda de direitos tem regra fiscal própria ainda não conferida (dúvida 32 em `docs/fiscal/duvidas.md`).
- Os proventos desses códigos já contam com o principal (ADR 0029).

## Decisão

- **Guardar os movimentos à parte**, na tabela `subscription_rights` (migração 0058), por carteira e por importação: desfazer a importação apaga os movimentos dela. Nada entra no ledger, então posição, preço médio, alocação, imposto e IRPF não mudam.
- **Linhas reconhecidas** (códigos de final 1, 2, 9, 10, 12 a 15): Direito de Subscrição (crédito) = recebido; liquidação com preço = compra ou venda; Cessão de Direitos (débito) = venda; Direitos de Subscrição - Exercido e - Não Exercido (débito); Recibo de Subscrição (crédito); Atualização (débito) = recibo convertido. Pedidos ("Solicitada"), transferências de custódia e o resto seguem contados como "Direitos e recibos de subscrição".
- **Posição** (`domain/portfolio/rights.py`): entradas somam e saídas baixam, nunca abaixo de zero. A "Atualização" do código principal (o evento de subscrição que já existia) baixa os recibos da mesma raiz que já existiam naquele dia.
- **Extrato já importado:** reenviar o mesmo arquivo grava só os movimentos de direitos que faltam, sem tocar no resto. Assim quem importou antes desta mudança não precisa desfazer nada.
- **Tela:** Posições ganha "Direitos e recibos de subscrição", com os em aberto, o resumo dos encerrados, o que foi pago em compras de direitos e recebido nas vendas, e os movimentos. A venda de direitos aparece com o aviso de que ainda não entra no imposto. **Atualização de 20/12/2026 (dúvida 32):** a venda de direitos passou a entrar no IR mensal, a 15% nas operações comuns (caso direitos-001), lida dos mesmos movimentos, ainda fora do ledger; a de recibos continua fora.

## Alternativas consideradas

| Alternativa                                             | Por que não                                                                                                                                                                        |
| ------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Direitos e recibos como negociações e eventos do ledger | Entrariam na posição, no preço médio, na alocação e no IR sem regra fiscal conferida; o recibo sem preço de subscrição viraria custo zero e encheria a central de inconsistências. |
| Só mostrar as linhas puladas, sem posição               | Não responde quantos direitos ou recibos a pessoa tem agora.                                                                                                                       |
| Exigir desfazer e reimportar o extrato                  | Perderia correções feitas à mão nos lançamentos daquele arquivo.                                                                                                                   |

## Consequências

- A pessoa vê a posição de direitos e recibos e o caminho até a conversão, sem risco para o preço médio e o imposto.
- A venda de direitos ainda não é apurada: fica visível com aviso até a dúvida fiscal 32 ser decidida.
- O custo da subscrição continua informado à mão no evento do papel principal (o extrato não o traz).
- Num provento de recibo ou direito que não bate com a posição, a tela do ativo não oferece "Lançar a compra que falta" (acréscimo de 2026-12-21): a quantidade conferida vem desta tabela, e uma compra no ledger não a mudaria. A dica manda reenviar o extrato do período da subscrição em Importar; se o extrato não traz esses movimentos, "Está certo" esconde o aviso.
- Direitos lidos das notas de corretagem seguem como pendência da nota (ADR 0028); um próximo passo pode levá-los para esta mesma tabela.
