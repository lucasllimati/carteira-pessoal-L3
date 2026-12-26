/**
 * Destino do "Compartilhar" do Android quando o service worker ainda não está ligado: ele é
 * quem guarda o arquivo. Aqui o envio é descartado sem ler, e a tela pede para repetir.
 */
export function POST(): Response {
  return new Response(null, { status: 303, headers: { Location: "/receber" } });
}
