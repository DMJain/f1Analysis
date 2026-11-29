// Shared UI components for admin and site. Raw TSX: each Next app lists @f1/ui in transpilePackages.

const COLORS = { pass: "#1a7f37", warn: "#9a6700", fail: "#cf222e" } as const;

export function StatusBadge({ status }: { status: keyof typeof COLORS }) {
  return <strong style={{ color: COLORS[status] }}>{status}</strong>;
}
