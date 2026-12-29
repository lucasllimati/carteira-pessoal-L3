/**
 * O nome curto de um lançamento do extrato. O banco escreve "Transferência recebida pelo Pix -
 * FULANO - •••.111.222-•• - BANCO X (0999) Agência: 1 Conta: 2"; na lista basta "Fulano", com
 * "Pix recebido" embaixo. O texto inteiro continua no detalhe, na busca e no arquivo.
 */
export type EntryName = {
  name: string;
  /** O que o texto diz do movimento ("Pix recebido"); null quando não diz. */
  how: string | null;
};

const PATTERNS: [RegExp, string][] = [
  [/^Transfer[êe]ncia recebida pelo Pix - /i, "Pix recebido"],
  [/^Transfer[êe]ncia enviada pelo Pix - /i, "Pix enviado"],
  // A Pluggy separa com "|": "Transferência Recebida|FULANO".
  [/^Transfer[êe]ncia recebida(?: - |\|)/i, "Transferência recebida"],
  [/^Transfer[êe]ncia enviada(?: - |\|)/i, "Transferência enviada"],
  [/^Pagamento efetuado\|/i, "Pagamento"],
  [/^Pagamento de boleto efetuado - /i, "Boleto pago"],
  [/^Compra no d[ée]bito - /i, "Compra no débito"],
  [/^Compra no cr[ée]dito - /i, "Compra no crédito"],
];

const SMALL_WORDS = new Set(["da", "das", "de", "do", "dos", "e", "em"]);

/** "MARIA DA SILVA" vira "Maria da Silva"; sigla (até 2 letras ou sem vogal) fica. */
function titleCase(text: string): string {
  if (text !== text.toUpperCase()) return text;
  return text
    .split(" ")
    .map((word, index) => {
      const lower = word.toLowerCase();
      if (index > 0 && SMALL_WORDS.has(lower)) return lower;
      if (word.length <= 2 || /[\d/.&]/.test(word) || !/[AEIOUÁÂÃÀÉÊÍÓÔÕÚ]/.test(word)) return word;
      return word.charAt(0) + lower.slice(1);
    })
    .join(" ");
}

export function entryName(description: string): EntryName {
  for (const [pattern, how] of PATTERNS) {
    if (!pattern.test(description)) continue;
    const [first] = description.replace(pattern, "").split(" - ");
    // Empresa individual: o CNPJ vem antes do nome.
    const name = titleCase(first.replace(/^[\d./-]{6,}\s+/, "").trim());
    if (name !== "") return { name, how };
  }
  return { name: titleCase(description), how: null };
}

/** O nome para mostrar: o que a pessoa deu ("Aspirador"), com o da loja embaixo, ou o curto. */
export function entryOf(item: { description: string; title?: string | null }): EntryName {
  const bank = entryName(item.description);
  return item.title ? { name: item.title, how: bank.name } : bank;
}
