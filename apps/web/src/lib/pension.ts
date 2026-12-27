/** Previdência privada: nomes dos planos e dos regimes (caso previdencia-001). */
import type { PensionPlan, PensionRegime } from "./api";

export const PENSION_PLAN_LABEL: Record<PensionPlan, string> = {
  pgbl: "PGBL (abate na declaração completa)",
  vgbl: "VGBL (não abate)",
};

export const PENSION_REGIME_LABEL: Record<PensionRegime, string> = {
  regressive: "Tabela regressiva (de 35% a 10%, pelo tempo)",
  progressive: "Tabela progressiva (a da declaração)",
};
