import Link from "next/link";

export default function Home() {
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col justify-center gap-6 px-4">
      <h1 className="text-3xl font-semibold tracking-tight">Carteira Pessoal</h1>
      <p className="text-zinc-600 dark:text-zinc-400">
        Investimentos, proventos, imposto de renda e finanças num só lugar. Primeira versão: calcule
        posições e preço médio a partir de uma planilha.
      </p>
      <Link
        href="/carteira"
        className="w-fit rounded-md bg-emerald-700 px-4 py-2 font-medium text-white hover:bg-emerald-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-700"
      >
        Abrir minha carteira
      </Link>
    </main>
  );
}
