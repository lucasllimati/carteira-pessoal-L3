"use client";

import { LogoutIcon } from "./icons";
import { usePortfolio } from "./portfolio-provider";

/** "Sair" como item de lista (menu Mais do celular). */
export function SignOutButton({ className = "" }: { className?: string }) {
  const { signOut } = usePortfolio();
  return (
    <button type="button" onClick={() => void signOut()} className={className}>
      <LogoutIcon className="text-muted size-5" />
      <span className="flex-1 text-left font-medium">Sair</span>
    </button>
  );
}
