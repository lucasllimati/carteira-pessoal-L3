import type { Limits } from "@/lib/concentration";
import { matchingProfile, RISK_PROFILES } from "@/lib/risk-profile";

/** Três pontos de partida para os limites; escolher um preenche os campos do cartão. */
export function RiskProfilePicker({
  limits,
  previous,
  onChoose,
  onUndo,
}: {
  limits: Limits;
  /** Limites de antes da escolha; `null` quando não há o que desfazer. */
  previous: Limits | null;
  onChoose: (limits: Limits) => void;
  onUndo: () => void;
}) {
  const current = matchingProfile(limits);
  return (
    <div role="group" aria-labelledby="perfil-titulo" className="flex flex-col gap-3">
      <div>
        <h3 id="perfil-titulo" className="text-sm font-semibold">
          Comece por um perfil
        </h3>
        <p className="text-muted max-w-prose text-sm">
          Escolher um perfil troca os dois limites abaixo, e você pode ajustar depois. É um ponto de
          partida, não uma recomendação de investimento.
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        {RISK_PROFILES.map((profile) => {
          const selected = profile.key === current;
          return (
            <button
              key={profile.key}
              type="button"
              aria-pressed={selected}
              onClick={() => onChoose(profile.limits)}
              className={`flex flex-col gap-1 rounded-xl border p-4 text-left text-sm ${
                selected ? "border-accent" : "border-line hover:border-muted"
              }`}
            >
              <span className="font-semibold">
                {selected && <span aria-hidden="true">✓ </span>}
                {profile.label}
              </span>
              <span className="tabular-nums">
                {`${profile.limits.asset}% por ativo, ${profile.limits.class}% por classe`}
              </span>
              <span className="text-muted text-xs">{profile.hint}</span>
            </button>
          );
        })}
      </div>
      {previous && (
        <button type="button" onClick={onUndo} className="self-start text-sm underline">
          Desfazer e voltar aos limites de antes
        </button>
      )}
    </div>
  );
}
