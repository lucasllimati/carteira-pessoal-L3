# 0060. Comunicados das empresas e dos fundos pelos arquivos da CVM

- **Status:** aceito
- **Data:** 2027-01-01
- **Decisores:** dono do projeto, que pediu uma lista de conferência do que os ativos dele comunicam, com link, o que já viu e o histórico.

## Contexto

Fatos relevantes, resultados, relatórios gerenciais e assembleias saem em sites diferentes, um por empresa ou gestora. Em 01/01/2027 as fontes públicas foram conferidas:

- **CVM, `ipe_cia_aberta_<ano>.zip`** (2 MB): tudo o que as empresas entregam, com assunto, data e link.
- **CVM, `eventual_fi_<ano>.csv`** (41 MB em dezembro): os documentos de todos os fundos, FII, Fiagro, FI-Infra e ETF, com tipo, mês e link, sem assunto.
- **Fundos.NET da B3:** a busca por fundo responde na hora, mas precisa do CNPJ de cada fundo, e os FI-Infra não estão mais lá.

## Decisão

1. **Os dois arquivos da CVM, inteiros, uma vez por dia e só ao abrir a tela.** Nenhum código sai do computador. Ficam os últimos 180 dias, na memória do servidor.
2. **Só o que interessa a quem investe:** fato relevante, resultado, relatório gerencial, assembleia (convocação, proposta e ata), apresentação, aviso aos acionistas, oferta de cotas e comunicado ao mercado. Boletim de voto, regulamento, assembleia de debenturista e atas do conselho ficam de fora.
3. **Lista de conferência:** sem marca, o comunicado é novo; a pessoa marca "Já vi", "Ver depois" ou "Dispensar", um a um ou a lista inteira, e pode desfazer.
4. **A marca guarda título, tipo, data e link** (`notice_marks`, migração 0117), copiados da CVM pelo servidor e nunca do pedido. O histórico continua depois que o comunicado sai do arquivo ou o ativo é vendido.
5. **Só links oficiais em https** (CVM e Fundos.NET); o app não abre nem lê o PDF.

## Alternativas

| Alternativa | Por que não |
| --- | --- |
| Busca do Fundos.NET, fundo por fundo | Mais nova, mas conta a um terceiro quais fundos a pessoa tem, não é documentada e não traz os FI-Infra. |
| Sites de relação com investidores | Um formato por empresa; quebraria o tempo todo. |
| Guardar todos os comunicados no banco | São milhares por semestre, quase todos de ativos que ninguém da casa tem. |
| Marcar como visto ao abrir o link | Abrir não é ler. Quem diz é a pessoa. |

## Consequências

- **Positivas:** uma tela só para tudo, sem nada da carteira sair.
- **Negativas:** a CVM atualiza os arquivos cerca de uma vez por semana, e a tela diz até que dia ela publicou. FI-Infra e ETF entregam pouca coisa por lá. Ativos do exterior e BDRs ficam de fora.
- **Revisar quando:** a CVM mudar o formato dos arquivos ou passar a publicar todo dia.
