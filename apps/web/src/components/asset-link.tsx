import Link from "next/link";

/** Endereço da tela do ativo (`/ativo?codigo=XPML11`). */
export function assetHref(ticker: string): string {
  return `/ativo?codigo=${encodeURIComponent(ticker)}`;
}

/** O código do ativo como link para a tela dele (tudo do ativo num lugar só). */
export function AssetLink({ ticker }: { ticker: string }) {
  return (
    <Link
      href={assetHref(ticker)}
      className="focus-visible:outline-brand -my-0.5 inline-block rounded-sm py-0.5 whitespace-nowrap underline-offset-4 hover:underline focus-visible:outline-2"
      title={`Abrir tudo de ${ticker}`}
    >
      {ticker}
    </Link>
  );
}
