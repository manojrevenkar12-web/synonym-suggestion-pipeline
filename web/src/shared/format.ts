export function eur(v: number): string {
  const sign = v < 0 ? "−" : "";
  return `${sign}€${Math.round(Math.abs(v)).toLocaleString("en")}`;
}

export const pct = (v: number, digits = 1) => `${(100 * v).toFixed(digits)}%`;

export function signed(v: number, digits = 1, unit = ""): string {
  const text = Math.abs(v).toFixed(digits);
  const s = Number(text) === 0 ? "" : v > 0 ? "+" : "−";
  return `${s}${text}${unit}`;
}

export const truthLabel: Record<string, string> = {
  two_way: "Same thing",
  one_way_ab: "Broad ⇒ specific",
  one_way_ba: "Specific ⇐ broad",
  substitute: "Alternatives",
  unrelated: "Unrelated",
};

export const truthGroup = (t: string) => (t.startsWith("one_way") ? "one_way" : t);

export function ruleText(r: { kind: string; a: string; b: string }): string {
  if (r.kind === "two_way") return `${r.a} ⇔ ${r.b}`;
  if (r.kind === "one_way") return `${r.a} ⇒ ${r.b}`;
  return `${r.a} ~ ${r.b}`;
}

export const kindName: Record<string, string> = {
  two_way: "two-way",
  one_way: "one-way",
  alt_correction: "alternative",
};
