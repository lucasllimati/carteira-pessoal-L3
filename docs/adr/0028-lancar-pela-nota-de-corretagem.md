# 0028. Lançar pela nota de corretagem e casar com folga de datas

- **Status:** Aceito (completa o ADR 0017)
- **Data:** 2026-12-19
- **Decisores:** dono do projeto (pedido de 2026-12-19: "permita inserir o ticker e tal para eu reaproveitar as notas"; "uma janela de alguns dias antes ou depois")

## Contexto

- Pelo ADR 0017, a nota só levava taxas e o pregão a lançamentos que já existiam. Sem o Excel da B3 do período na carteira, nenhuma linha casava: um envio real de 24 notas deu 0 de 103.
- A nota de ações não traz o código, só o nome abreviado ("TAURUS ARMAS PN N2"). Hoje a pessoa não tinha como dizer qual é o ativo.
- O casamento exigia o dia exato: o pregão, ou a liquidação para o que veio do extrato de Movimentação. Um feriado ou um extrato com outro dia deixava a linha sem par.
- A pessoa quer usar as duas fontes, o Excel da B3 e o PDF da nota, em qualquer ordem, sem lançar duas vezes.

## Decisão

- **Folga de datas** (`domain/brokerage.py`, `NEAR_DAYS = 5` dias corridos):
  - o casamento procura primeiro no dia exato, cada linha sozinha e depois as que faltam somadas (a B3 junta as compras do dia); só então vem a folga, de novo linha sozinha e depois somadas. Assim a soma do dia não perde uma linha para um lançamento de outro dia, que costuma ser de outra nota (correção de 2026-12-19);
  - sem candidato, aceita lançamentos até 5 dias antes ou depois do dia que o lançamento representa (`Match.near`);
  - fora do dia exato, a linha casa sozinha só quando a nota traz o código (FII) ou o código já é conhecido; sem o código, o lançamento é só oferecido e a pessoa confirma.
- **Lançar pela nota:**
  - a linha sem nenhum candidato (que falta) pode virar compra ou venda com o código que a pessoa confirma; a que tem um candidato perto (ambígua) não, para não duplicar;
  - a data é a do pregão, e vêm junto a quantidade, o preço, a parte das taxas e, na venda com o líquido confirmado, a parte do IRRF;
  - o registro em `brokerage_note_fees` ganha `is_created` (migração 0055). Desfazer a nota apaga o que ela criou, a não ser que a pessoa tenha mudado a taxa ou a data depois;
  - o histórico dos ativos tocados é conferido; uma venda sem posição recusa o pedido inteiro, com o motivo.
- **Ligar à mão** (pedido do dono, 2026-12-19): a linha que falta porque a quantidade ou o preço não batem (`different`) oferece os lançamentos do mesmo lado e ativo nos dias da nota (com a folga). A pessoa escolhe um e ele leva as taxas. Se ela marcar "Usar a quantidade e o preço da nota", o lançamento passa a ter os valores da nota:
  - o antes e o depois ficam em `brokerage_note_fees` (`previous_quantity`, `applied_quantity`, `previous_price`, `applied_price`; migração 0056);
  - desfazer volta o de antes se o lançamento continua como a nota deixou; aplicar a mesma nota de novo mantém a correção;
  - os ativos corrigidos são revalidados: se uma venda ficaria sem posição, o pedido inteiro é recusado com o motivo;
  - só a linha que falta pode pedir a correção, só quando é a única linha ligada ao lançamento e só com o código da linha (da nota ou lembrado) igual ao do lançamento: sem código, a oferta pode trazer outro ativo, e a correção mudaria a posição dele;
  - aplicar de novo refaz a correção só quando a linha escolhida pede os mesmos valores.
- **Direitos e recibos de subscrição** (pedido do dono, 2026-12-19): a linha com código de direito ou recibo (finais 1, 2, 9 e 10 nas ações; 12 a 15 nos FIIs) ou com título "DO 11,55", "DP …", "DIR", "REC" fica de fora com o motivo `rights`. Ela não pode ser lançada (a carteira ainda não guarda essa posição, e a venda ficaria sem posição), e o resto da nota entra. A nota guarda quantas linhas ficaram de fora (`left_out`, `rights_left_out`) e aparece em "Pendências das notas" até ser lida de novo.
- **Código pelo nome:**
  - a sugestão vem do código da nota; senão, do código que a pessoa já deu ao título (`note_titles`, por pessoa);
  - senão, do nome da empresa no Cadastro (`domain/note_titles.py`): a raiz de 4 letras mais o dígito da classe (ON 3, PN 4, PNA 5, PNB 6, UNT 11);
  - na dúvida, não há sugestão e a pessoa digita;
  - o código usado num título sem código (lançado ou casado) fica lembrado e passa a valer no casamento das próximas notas.
- **Sem duplicar entre fontes:**
  - a Movimentação que chega depois já casava com qualquer lançamento de outra fonte (ADR 0004);
  - o Excel de Negociação e o modelo CSV agora também reconhecem o negócio criado por uma nota (`NOTE_SOURCE`), só no mesmo pregão (uma compra igual dias depois é outra), e não o gravam de novo;
  - as taxas da nota ficam;
  - o lançamento confirmado por um arquivo passa a ser dele (`is_created` volta a `false`): desfazer a nota depois só volta as taxas e a data, sem apagar a compra.

## Alternativas consideradas

| Alternativa                                                    | Por que não                                                                                                                       |
| -------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Janela do mês inteiro                                          | No mês é comum outra compra igual (mesma quantidade e preço); casaria o negócio errado em silêncio.                               |
| Folga de datas também sem o código                             | O nome sem código aceita qualquer ativo: duas compras de 100 a R$ 10 de empresas diferentes casariam trocadas. A pessoa confirma. |
| Abrir o formulário de lançamento já preenchido para cada linha | Dezenas de notas viram dezenas de formulários, e as taxas e o IRRF teriam de ser copiados à mão.                                  |
| Lista fixa nome → código de todas as empresas da B3            | Exigiria baixar e manter a lista. O Cadastro e a memória da pessoa resolvem o caso comum sem enviar nada a terceiros.             |
| Marcar o lançamento criado com uma importação (`imports`)      | A nota já tem o registro do que mudou; uma importação falsa apareceria na lista de arquivos e no desfazer de importações.         |

## Consequências

- A tela de notas serve sem o Excel da B3. O Excel continua sendo o caminho mais completo, porque traz proventos e eventos.
- Um lançamento criado pela nota aparece em Compras e vendas como lançado à mão. Editá-lo funciona como em qualquer outro.
- Desfazer uma nota cujas compras são usadas por vendas posteriores é recusado com o motivo: desfaça antes as notas mais novas.
- A exportação LGPD passa à versão 38, com `note_titles` e `is_created`, e à 39 com a quantidade e o preço corrigidos.
- A venda de direitos de subscrição não entra na carteira: vai para a posição de direitos (ADR 0030) e, desde 20/12/2026, para o IR mensal (caso direitos-001).
- A correção pela nota muda a quantidade e o preço de um lançamento importado, sem trocar a `dedupe_key`: reimportar o arquivo não o duplica nem desfaz a correção (como numa edição à mão).
- Só nomes de empresas são lembrados: nenhum dado pessoal novo. Os códigos digitados passam pela mesma validação dos lançamentos.
