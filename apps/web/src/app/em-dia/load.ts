import type { Portfolio } from "@/lib/api";
import * as api from "@/lib/api";
import {
  backupCheck,
  banksCheck,
  type Freshness,
  holdingsCheck,
  investmentsCheck,
  ordered,
  quotesCheck,
  statementCheck,
} from "@/lib/freshness";

/** Cada fonte por si: uma que falhe não esconde as outras. */
export async function loadSources() {
  const [banks, accounts, statements, imports, holdings, backup] = await Promise.allSettled([
    api.getBanks(),
    api.listFinanceAccounts(),
    api.listFinanceImports(),
    api.listImports(),
    api.listHoldings(),
    api.getBackupStatus(),
  ]);
  const value = <T>(result: PromiseSettledResult<T>) =>
    result.status === "fulfilled" ? result.value : null;
  return {
    banks: value(banks),
    accounts: value(accounts),
    statements: value(statements),
    imports: value(imports),
    holdings: value(holdings),
    backup: value(backup),
  };
}

export type Sources = Awaited<ReturnType<typeof loadSources>>;
export const SOURCE_COUNT = 6;

export function checkSources(
  read: Sources,
  portfolio: Pick<Portfolio, "positions"> | null,
  quotes: boolean,
  now: Date,
): Freshness[] {
  return ordered(
    [
      read.banks && banksCheck(read.banks.links, now),
      read.banks &&
        read.accounts &&
        read.statements &&
        statementCheck(read.accounts, read.banks.links, read.statements, now),
      portfolio && quotesCheck(portfolio.positions, quotes, now),
      read.imports && investmentsCheck(read.imports, now),
      read.holdings && holdingsCheck(read.holdings, now),
      read.backup && backupCheck(read.backup, now),
    ].filter((item) => item !== null),
  );
}
