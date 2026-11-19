import type { OpportunityTag } from "@/lib/analysis";

const TAG: Record<OpportunityTag, { label: string; tone: string }> = {
  below_average: { label: "abaixo do PM", tone: "bg-brand/10 text-brand" },
  near_average: { label: "perto do PM", tone: "bg-mist text-ink" },
  below_ceiling: { label: "abaixo do teto", tone: "bg-brand/10 text-brand" },
  above_ceiling: { label: "acima do teto", tone: "bg-warn-bg text-warn-ink" },
};

/** Selos de oportunidade: sempre com texto, a cor só reforça. */
export function Tags({ tags }: { tags: OpportunityTag[] }) {
  if (tags.length === 0) return null;
  return (
    <span className="flex flex-wrap gap-1.5">
      {tags.map((tag) => (
        <span
          key={tag}
          className={`${TAG[tag].tone} rounded-full px-2 py-0.5 text-xs font-semibold whitespace-nowrap`}
        >
          {TAG[tag].label}
        </span>
      ))}
    </span>
  );
}
