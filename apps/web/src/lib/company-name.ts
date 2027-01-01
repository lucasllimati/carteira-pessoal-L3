/**
 * Nome curto da gestora e do administrador: a CVM traz a razão social ("Patria Investimentos
 * Ltda"), comprida e escrita de jeitos diferentes. Só na tela: o cadastro guarda o nome
 * completo, que vai para a ficha do Imposto de Renda.
 *
 * - Só encurta razão social (com Ltda, S.A., DTVM…); o nome que a pessoa deu fica como está.
 * - As casas mais comuns têm nome fixo; as outras só perdem o final ("Gestão de Recursos Ltda").
 * - Em liquidação, o nome fica inteiro: é um aviso que não pode sumir.
 */

const LEGAL = /\b(?:ltda|s\.a|s\/a|sa|dtvm|cctvm|ccvm|distribuidora|corretora)\b/;

/** Começo da razão social, sem acento e em minúsculas → nome na tela. */
const KNOWN: [string, string][] = [
  ["af invest", "AF Invest"],
  ["alianza", "Alianza"],
  ["apex group", "Apex Group"],
  ["banco daycoval", "Daycoval"],
  ["br-capital", "BR-Capital"],
  ["bresco", "Bresco"],
  ["btg pactual", "BTG Pactual"],
  ["capitania", "Capitânia"],
  ["genial investimentos", "Genial"],
  ["hedge investments", "Hedge"],
  ["hsi", "HSI"],
  ["intrag", "Intrag"],
  ["itau unibanco", "Itaú"],
  ["kinea", "Kinea"],
  ["maua capital", "Mauá Capital"],
  ["oliveira trust", "Oliveira Trust"],
  ["patria vbi", "Pátria VBI"],
  ["patria investimentos", "Pátria"],
  ["rio bravo", "Rio Bravo"],
  ["s3 caceis", "S3 Caceis"],
  ["sparta", "Sparta"],
  ["suno", "Suno"],
  ["trx", "TRX"],
  ["valora", "Valora"],
  ["vinci", "Vinci"],
  ["vortx", "Vórtx"],
  ["xp", "XP"],
];

const ENDING =
  /[\s,.-]+(?:ltda\.?|s\.a\.?|s\/a|dtvm|cctvm|ccvm|(?:distribuidora|corretora) de (?:t[ií]tulos e )?valores(?: mobili[aá]rios)?|(?:gestora|gest[aã]o|administradora|administra[cç][aã]o) de (?:recursos|investimentos|ativos)|servi[cç]os financeiros|asset management)\.?$/i;

const plain = (text: string) =>
  text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();

export function shortCompany(name: string): string {
  const folded = plain(name);
  if (!LEGAL.test(folded) || folded.includes("liquidacao")) return name;
  const known = KNOWN.find(([start]) => folded === start || folded.startsWith(`${start} `));
  if (known) return known[1];
  let short = name.trim();
  while (ENDING.test(short)) short = short.replace(ENDING, "");
  return short || name;
}
