export const accession = (id: number) => `J-${String(id).padStart(4, "0")}`;

export function score(n: number | null | undefined, digits = 1): string {
  return n == null ? "—" : n.toFixed(digits);
}

export function money(n: number | null | undefined, currency?: string | null): string {
  if (n == null) return "—";
  const abs = Math.abs(n);
  const short = abs >= 1e7 ? `${(n / 1e7).toFixed(1)}cr` : abs >= 1e5 && currency === "INR" ? `${(n / 1e5).toFixed(1)}L`
    : abs >= 1e3 ? `${Math.round(n / 1e3)}k` : String(Math.round(n));
  return currency ? `${currency} ${short}` : short;
}

export function when(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString(undefined, { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function day(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" });
}

export function ago(iso: string | null | undefined): string {
  if (!iso) return "never";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}
