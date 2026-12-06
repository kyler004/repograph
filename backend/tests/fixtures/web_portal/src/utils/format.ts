export function formatCurrency(cents: number): string {
  return `$${(cents / 100).toFixed(2)}`;
}

function legacyFormatCents(cents: number): string {
  return `${cents} cents`;
}
