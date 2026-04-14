import type { CoverageStatus } from "@/lib/types";

const CONFIG: Record<CoverageStatus, { label: string; className: string }> = {
  covered: {
    label: "Covered",
    className: "bg-green-500/15 text-green-500 border-green-500/30",
  },
  partial: {
    label: "Partial",
    className: "bg-yellow-500/15 text-yellow-500 border-yellow-500/30",
  },
  not_covered: {
    label: "Not Covered",
    className: "bg-red-500/15 text-red-500 border-red-500/30",
  },
  unknown: {
    label: "Unknown",
    className: "bg-zinc-500/15 text-zinc-400 border-zinc-500/30",
  },
};

export function CoverageBadge({ status }: { status: CoverageStatus }) {
  const { label, className } = CONFIG[status];
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium ${className}`}
    >
      {label}
    </span>
  );
}
