/** "Itaúsa" embaixo do código; some sem cotação (o nome vem com ela) ou igual ao código. */
export function AssetName({ name, ticker }: { name?: string | null; ticker: string }) {
  if (!name || name.toUpperCase() === ticker) return null;
  return (
    <span title={name} className="text-muted block max-w-56 truncate text-xs font-normal">
      {name}
    </span>
  );
}
