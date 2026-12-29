"use client";

import { useState } from "react";

import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";

/** O diário lido do servidor e a ação em curso: cada mudança lê de novo. */
export function useDecisions() {
  const all = useResource(api.listPurchaseReasons);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>): Promise<boolean> {
    setBusy(true);
    setError(null);
    try {
      await action();
      await all.reload();
      return true;
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Não deu certo.");
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { state: all.state, reload: all.reload, busy, error, run };
}
