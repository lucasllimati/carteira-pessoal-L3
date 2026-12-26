"use client";

import { useCallback } from "react";

import { useResource } from "@/components/use-resource";
import type { WatchItem } from "@/lib/api";
import { todayIso } from "@/lib/forms";
import { belowBook, loadWatchReports, watchCodes } from "@/lib/watch-multiples";

/** Balanços e informes dos ativos acompanhados; sem código a perguntar, nem chama a API. */
export function useWatchReports(items: readonly WatchItem[]) {
  const codes = watchCodes(items).join(",");
  const reports = useResource(
    useCallback(() => loadWatchReports(codes === "" ? [] : codes.split(",")), [codes]),
  );
  return { ...reports, asked: codes !== "" };
}

/** Quantos acompanhados estão no P/VP máximo que a pessoa definiu, ou abaixo. */
export function useBelowBook(items: readonly WatchItem[]): number {
  const limited = items.filter((item) => item.max_price_to_book !== null);
  const { state } = useWatchReports(limited);
  if (state.kind !== "ready") return 0;
  return limited.filter((item) => belowBook(item, state.data, todayIso())).length;
}
