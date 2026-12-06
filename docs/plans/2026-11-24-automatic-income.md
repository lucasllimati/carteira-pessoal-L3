# Proventos automáticos (dados públicos da B3): plano

Pedido do dono, em 23/11: "quero e preciso que implementem os proventos automáticos, caso não tenha no arquivo da B3 ou subiu um arquivo diferente ele pesquisa a quantidade". Fonte escolhida em 24/11: **(A) dados públicos da B3**, com o Yahoo para conferir.

- O plano gratuito do brapi não traz proventos; o Pro custa R$ 116,66/mês.
- Os dados da B3 são os oficiais e trazem tipo, data com, data de pagamento e valor bruto por ação ou cota.

## Decisões

- **Fonte:** as rotas públicas do site da B3 (`sistemaswebb3-listados.b3.com.br`):
  - empresas: `listedCompaniesProxy/CompanyCall/GetListedSupplementCompany`;
  - FIIs: `fundsProxy/fundsCall/GetListedSupplementFunds`.

  Não são documentadas e podem mudar: cada resposta é validada, e o que não passa vira "não consegui buscar X", sem travar nada. Sai só o código de 4 letras da empresa ou do fundo, num clique explícito ("Buscar proventos na B3"). ADR 0011.

- **Do anúncio ao ativo:** o ISIN identifica a classe.
  - `BRITSAACNOR0` → ITSA3 e `BRITSAACNPR7` → ITSA4 (ON 3, PN 4, PNA 5, PNB 6);
  - units (`CDAM`) e cotas de FII (`CTF`) → 11;
  - recibos e direitos (outros ISIN) ficam fora.
- **Quantidade:** a posição no fechamento da **data com** (`lastDatePrior`), calculada do ledger da carteira em uso. Sem posição nessa data, o anúncio não gera nada.
- **Tipos:**
  - "DIVIDENDO" → dividendo;
  - "JRS CAP PROPRIO" → JCP;
  - "RENDIMENTO" → rendimento;
  - amortização e outros tipos ficam fora, porque amortização reduz o custo e não é renda; o app avisa.
- **Valor:** bruto = quantidade × valor por ação.
  - JCP: líquido = bruto − IRRF.
  - IRRF do JCP, pela maior alíquota entre a da aprovação (`approvedOn`) e a do pagamento; sem aprovação, a do pagamento (dúvida 20), regra versionada em `domain/tax/rules.py`:
    - 15% até 31/12/2025 (Lei 9.249/1995, art. 9º, § 2º);
    - **17,5% desde 1º/1/2026** (LC 224/2025, que alterou o § 2º; Decreto 12.808/2025).
  - Dividendos e rendimentos de FII: líquido = bruto.
  - Os 10% da Lei 15.270/2025 seguem sem cálculo (dúvida 2).
  - Arredondamento a centavos HALF_EVEN no fim. O valor é **estimado**: o arquivo da B3 traz o real.
- **Guardar** como provento com `origin = 'auto'`, o bruto (`gross_amount`) e a data com (migração 0015). Os importados e os manuais ganham `origin` `import` e `manual`.
- **Sem duplicar:**
  - o anúncio é pulado se a carteira já tem provento do mesmo ativo, tipo e data de pagamento (manual ou importado);
  - chave própria por anúncio;
  - ao importar o Excel de Movimentação, os automáticos do mesmo ativo, tipo e data de pagamento são **substituídos** pelos do arquivo.
- **Pagamento futuro** fica guardado e aparece como "a receber", como já acontece com os manuais.
- **Uma busca por pessoa de cada vez** (trava como a dos relatórios), até 100 empresas ou fundos por busca e prazo por chamada.

## Tarefas (este PR)

1. Regra fiscal do IRRF do JCP (versões, fontes), caso `docs/fiscal/casos/jcp-001-irrf.md`, teste `@pytest.mark.fiscal`, dúvida nova (crédito × pagamento na virada da alíquota).
2. Domínio `domain/income_auto.py`: anúncio, ISIN → ticker, estimativa (bruto, IRRF, líquido).
3. Adaptador `adapters/market_data/b3_income.py` (validação, prazos, golden files sintéticos).
4. Migração 0015 e repositório (origem, bruto, substituição na importação).
5. Caso de uso e rota `POST /income/auto-sync`; `origin`/`gross_amount` no extrato.
6. Web: botão "Buscar proventos na B3", resumo e selo "automático (estimado)".
7. Docs: ADR 0011, modelo de dados, threat model, fluxos, READMEs; revisões `security-auditor`, `code-reviewer` e `tax-validator`.

## Revisão (28/11/2026)

As revisões de segurança, código e fiscal mudaram o desenho: busca em três fases (sem conexão presa durante a B3, gravação sob `lock_user`), cache por código, conciliação a cada busca (cria, atualiza, apaga o estimado velho dentro da janela da resposta), real casado por anúncio (`without_real`), manual substitui o estimado, excluído não volta (`income_auto_dismissals`), data com futura não é estimada, IRRF sobre o bruto arredondado. Decisões do dono no mesmo dia: o estimado fica fora das linhas do IRPF (caso irpf-005) e, na virada dos 17,5%, vale a maior alíquota entre aprovação e pagamento (dúvida 20). Detalhes no ADR 0011 e no histórico do threat model.

## Próximo PR

Conferência pelo Yahoo: datas e valores por ação do Yahoo (sem o ajuste de desdobramento) comparados com os da B3. Divergência ou ausência vira aviso "conferir", e nada é criado a partir do Yahoo.
