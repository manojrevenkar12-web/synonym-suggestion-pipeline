export type Interval = { mean: number; lo: number; hi: number };

export type Rule = { kind: "two_way" | "one_way" | "alt_correction"; a: string; b: string };

export type Design = {
  name: string;
  label: string;
  stores: number;
  revenue_per_1k: Interval;
  satisfied: Interval;
  zero_results: Interval;
  first_query: number;
  top3_irrelevant: number;
  rules: number;
  right: number;
  acceptable: number;
  wrong: number;
  missed: number;
  review_minutes: number;
};

export type Tried = { rule: Rule; affected: number; gain_per_1k: number; lower: number; upper: number; ships: boolean };

export type Truth = "two_way" | "one_way_ab" | "one_way_ba" | "substitute" | "unrelated";

export type DecisionRow = {
  a: string;
  b: string;
  truth: Truth;
  confidence: number;
  probabilities: Record<string, number>;
  shipped: Rule | null;
  tried: Tried[];
};

export type Results = {
  split: "dev" | "heldout";
  stores: number;
  sessions_per_store: number;
  designs: Design[];
  comparisons: Record<string, Record<string, Interval>>;
  oracle_gain_captured: Interval;
  satisfied_by_kind: Record<string, Record<string, number>>;
  decisions: DecisionRow[];
};

export type Claim = { id: string; text: string; check: string; holds: boolean; lhs: number; rhs: number };
