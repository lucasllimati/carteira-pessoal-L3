/** Teclado das abas (padrão WAI-ARIA): setas andam em ciclo, Home e End vão às pontas. */
export function moveTab<T>(values: readonly T[], current: T, key: string): T | null {
  const at = values.indexOf(current);
  if (at < 0 || values.length === 0) return null;
  switch (key) {
    case "ArrowRight":
      return values[(at + 1) % values.length] ?? null;
    case "ArrowLeft":
      return values[(at - 1 + values.length) % values.length] ?? null;
    case "Home":
      return values[0] ?? null;
    case "End":
      return values[values.length - 1] ?? null;
    default:
      return null;
  }
}
