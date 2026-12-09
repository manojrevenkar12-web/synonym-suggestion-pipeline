import { eur, pct } from "../../shared/format";
import type { Results } from "../../shared/types";
import "./verdict.css";

export const PIPELINE = "platform";
export const STATUS_QUO = "manual_review";

export function Verdict({ results }: { results: Results }) {
  const by = Object.fromEntries(results.designs.map((d) => [d.name, d]));
  const p = by[PIPELINE];
  const b = by[STATUS_QUO];
  const diff = results.comparisons[STATUS_QUO]?.revenue_per_1k;
  if (!p || !b || !diff) return null;
  const where = results.split === "heldout" ? "held-out" : "dev";
  return (
    <section className="verdict" aria-labelledby="verdict-title">
      <h1 id="verdict-title">
        On {results.stores} {where} stores, typing each synonym and replaying it on click logs earned {eur(diff.mean)} more
        per 1,000 search sessions than a merchant reviewing today’s suggestions, and shipped {p.wrong} wrong{" "}
        {p.wrong === 1 ? "rule" : "rules"} to the merchant’s {b.wrong}.
      </h1>
      <p className="lede">
        95% interval {eur(diff.lo)} to {eur(diff.hi)}. The pipeline reaches {pct(results.oracle_gain_captured.mean, 0)} of
        the gain an oracle that knows every store’s true synonyms gets, with no merchant time. Stores and shoppers are
        simulated; the true relation of every word pair is known.
      </p>
    </section>
  );
}
