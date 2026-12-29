# 0017. Nota de corretagem em PDF: lida no servidor, em processo separado, sem guardar o arquivo

- **Status:** Aceito (completado pelo [0028](0028-lancar-pela-nota-de-corretagem.md): lançar pela nota e folga de datas)
- **Data:** 2026-12-04
- **Decisores:** dono do projeto

## Contexto

Os arquivos da B3 não trazem corretagem nem emolumentos, e essas despesas entram no custo
(Perguntão IRPF 2026, pergunta 708; `docs/fiscal/duvidas.md`, dúvida 22). Quem informa é a
nota de corretagem, um PDF muitas vezes com senha e cheio de dado pessoal (CPF, conta,
endereço). Ler PDF no servidor é abrir, com uma biblioteca grande, um arquivo que veio de fora.

## Decisão

- **Biblioteca:** `pdfplumber` (sobre o `pdfminer.six`), a mesma do anonimizador que gerou as
  amostras; o texto é extraído com o desenho da página, porque as colunas da SINACOR
  dependem dele. Sem OCR.
- **Processo separado por leitura** (`connectors/sinacor/pdf_worker.py`, `python -I`): sem as
  variáveis de ambiente do app (segredos), com 30 s de limite, tetos de páginas, tamanho de
  folha e caracteres e 1 GiB de memória (`RLIMIT_AS`; no Windows, um Job Object em
  `win_memory.py`). Só vale o que está dentro da folha. Quebrar ou travar derruba só ele.
- **Senha:** vai no envio, passa ao processo pela entrada padrão (nunca por argumento) e não é
  gravada, registrada nem devolvida em mensagem.
- **O PDF não é guardado.** Ficam número, datas, totais, nome (3 dígitos ou mais viram `****`)
  e SHA-256 do arquivo e o que mudou em cada lançamento. É uma exceção à camada "raw" das
  importações: guardar a nota seria guardar CPF e endereço sem uso.
- **Vários arquivos num pedido só** (revisão de 2026-12-05): casar tudo junto é o que impede
  dois arquivos de pegarem o mesmo lançamento e deixa as datas serem conferidas em conjunto.
  Um pedido conta uma vez no limite de importações. Os arquivos são abertos um a um, com
  prazo para o envio (80 s; a web repassa o pedido por até 90 s, revisão de 2026-12-19).
- **Prévia e depois gravação, sem estado no meio:** a tela reenvia arquivos, senha e escolhas; o
  servidor casa o envio inteiro de novo, como na prévia, e só aceita o que o próprio
  casamento oferece. Mais de mil lançamentos iguais num dia são recusados.
- **A nota não cria negócios:** só acerta taxas e, no que veio pela liquidação, o pregão.
- **IRRF da nota** (decisão de 2026-12-05): quando o "Líquido para" mostra que o valor saiu
  do dinheiro (ou a nota diz zero), ele é repartido entre as vendas pelo valor, guardado junto
  do que a nota mudou e usado na apuração do mês no lugar da estimativa (casos irrf-006 e
  irrf-007). Valor acima de 0,005% das vendas (um centavo de folga) não é aceito. Desfazer a
  nota, ou editar a venda (data, ativo, lado, quantidade, preço ou moeda), volta à estimativa.
- **Limites:** até 100 arquivos, 2 MB cada e 40 MB juntos (eram 30 e 10 MB até 2026-12-19, a pedido do dono), limite de alterações de importação,
  uma leitura por pessoa e duas no processo.

## Alternativas consideradas

| Alternativa                       | Por que não                                                                                                                                                                                                                                              |
| --------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Ler o PDF no navegador            | O arquivo não sairia do aparelho, mas pediria um leitor de PDF no pacote da web e um segundo jeito de extrair o desenho; o servidor teria de aceitar texto montado no cliente. O app já recebe os outros arquivos no servidor, que é da própria família. |
| Ler dentro do processo da API     | Um PDF malformado poderia esgotar memória ou CPU da API, e uma falha do leitor teria os segredos à mão.                                                                                                                                                  |
| Guardar o PDF cifrado             | Retenção de dado pessoal sem necessidade: o que desfazer precisa já fica nas tabelas.                                                                                                                                                                    |
| Serviço externo de PDF para texto | Mandaria a nota, com CPF, a terceiros.                                                                                                                                                                                                                   |

## Consequências

- **Positivas:** custo exato no preço médio sem digitar; arquivo e senha não ficam em lugar nenhum.
- **Negativas / custos:** cada leitura abre um processo (cerca de um segundo). O processo
  separado **não é uma caixa de areia**: roda com o mesmo usuário do sistema, sem bloqueio de
  rede nem de disco. O teto de memória do Windows é código próprio (`ctypes`). Uma
  dependência a mais para atualizar.
- **Revisar quando:** o acesso for aberto a quem não é da família (isolar em contêiner), houver
  nota que só existe como imagem (OCR) ou layout de outra corretora que o texto não resolva.
