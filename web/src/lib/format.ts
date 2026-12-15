const numFmt = new Intl.NumberFormat("en-PK", { maximumFractionDigits: 0 });
const pkrFmt = new Intl.NumberFormat("en-PK", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export function formatInt(value: number): string {
  return numFmt.format(value);
}

export function formatPkr(paisa: number | null | undefined): string {
  if (paisa === null || paisa === undefined) return "Review only";
  return `PKR ${pkrFmt.format(paisa / 100)}`;
}

export function formatPct(ratio: number): string {
  return `${(ratio * 100).toFixed(2)}%`;
}
