import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useMemo, useState } from "react";
import { kindName, ruleText, signed, truthGroup, truthLabel } from "../../shared/format";
import type { DecisionRow, Results, Tried } from "../../shared/types";
import { EmptyState } from "../../shared/ui/states";
import { Tip } from "../../shared/ui/Tip";
import "./ledger.css";

const DOMAIN: [number, number] = [-8, 12];
const x = (v: number) => (100 * (Math.min(Math.max(v, DOMAIN[0]), DOMAIN[1]) - DOMAIN[0])) / (DOMAIN[1] - DOMAIN[0]);
const ZERO = x(0);

const FILTERS = [
  { id: "all", label: "All pairs" },
  { id: "two_way", label: "Same thing" },
  { id: "one_way", label: "Broad and specific" },
  { id: "substitute", label: "Alternatives" },
  { id: "unrelated", label: "Unrelated" },
] as const;
type Filter = (typeof FILTERS)[number]["id"];

/** The verdict shown for a pair: the rule that shipped, else the most promising one replayed. */
export function shownVerdict(d: DecisionRow): Tried | null {
  if (!d.tried.length) return null;
  return d.tried.find((t) => t.ships) ?? [...d.tried].sort((a, b) => b.gain_per_1k - a.gain_per_1k)[0] ?? null;
}

export function guessText(name: string, a: string, b: string): string {
  if (name === "two_way") return "two-way";
  if (name === "one_way_ab") return `one-way ${a} ⇒ ${b}`;
  if (name === "one_way_ba") return `one-way ${b} ⇒ ${a}`;
  return "not a synonym";
}

const bestGuess = (d: DecisionRow) => Object.entries(d.probabilities).sort((a, b) => b[1] - a[1])[0] ?? ["none", 0];

export function RuleLedger({ results }: { results: Results }) {
  const [filter, setFilter] = useState<Filter>("all");
  const reduce = useReducedMotion();
  const rows = useMemo(
    () =>
      [...results.decisions].sort((a, b) => {
        const va = shownVerdict(a);
        const vb = shownVerdict(b);
        if (!!a.shipped !== !!b.shipped) return a.shipped ? -1 : 1;
        return (vb?.gain_per_1k ?? -99) - (va?.gain_per_1k ?? -99);
      }),
    [results.decisions],
  );
  const count = (f: Filter) => (f === "all" ? rows.length : rows.filter((d) => truthGroup(d.truth) === f).length);
  const shown = filter === "all" ? rows : rows.filter((d) => truthGroup(d.truth) === filter);
  const shipped = rows.filter((d) => d.shipped).length;

  return (
    <section className="block" aria-labelledby="ledger-title">
      <h2 id="ledger-title">Every mined pair on one store, and why it shipped or not</h2>
      <p className="lede">
        Mining found {rows.length} pairs; {shipped} shipped. Each line is the replayed gain in clicks per 1,000 affected
        searches with its 90% interval. A rule ships only when the whole interval sits right of zero. Colour is the pair’s
        true relation, which the pipeline never sees.
      </p>
      <div className="segmented ledger-filter" role="tablist" aria-label="True relation">
        {FILTERS.map((f) => (
          <button key={f.id} type="button" role="tab" aria-selected={filter === f.id} className={filter === f.id ? "on" : ""} onClick={() => setFilter(f.id)}>
            {f.label} <span className="count">{count(f.id)}</span>
          </button>
        ))}
      </div>
      {shown.length === 0 ? (
        <EmptyState title="No pairs of this kind on this store">Mining found none; pick another relation.</EmptyState>
      ) : (
        <div className="ledger">
          <div className="ledger-head" aria-hidden="true">
            <span>Pair</span>
            <span>Classifier’s guess</span>
            <span className="ledger-axis">
              <span style={{ left: `${x(DOMAIN[0])}%` }}>{DOMAIN[0]}</span>
              <span style={{ left: `${ZERO}%` }}>0</span>
              <span style={{ left: `${x(DOMAIN[1])}%` }}>+{DOMAIN[1]}</span>
            </span>
            <span>Shipped</span>
          </div>
          <ul>
            <AnimatePresence initial={false}>
              {shown.map((d, i) => (
                <motion.li
                  key={`${d.a}|${d.b}`}
                  layout={!reduce}
                  initial={reduce ? false : { opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={reduce ? { opacity: 0, transition: { duration: 0 } } : { opacity: 0, transition: { duration: 0.14 } }}
                  transition={{ duration: 0.22, ease: [0.2, 0, 0, 1] }}
                >
                  <LedgerRow d={d} index={i} reduce={!!reduce} />
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
        </div>
      )}
    </section>
  );
}

function LedgerRow({ d, index, reduce }: { d: DecisionRow; index: number; reduce: boolean }) {
  const v = shownVerdict(d);
  const group = truthGroup(d.truth);
  const [guess, p] = bestGuess(d);
  const left = v ? x(v.lower) : 0;
  const right = v ? x(v.upper) : 0;
  const origin = v && right > left ? `${(100 * (ZERO - left)) / (right - left)}% 50%` : "50% 50%";
  return (
    <Tip className={`ledger-row truth-${group}`} tip={<RowTip d={d} />}>
      <span className="pair">
        <span className="swatch" aria-hidden="true" />
        <span>
          {d.a} / {d.b}
          <span className="truth">{truthLabel[d.truth]}</span>
        </span>
      </span>
      <span className="guess">
        {guessText(guess, d.a, d.b)} <span className="muted">{p.toFixed(2)}</span>
      </span>
      <span className="track" aria-label={v ? `replayed ${signed(v.gain_per_1k, 2)} clicks per 1,000 searches` : "not replayed"}>
        {v ? (
          <>
            <span className="zero" style={{ left: `${ZERO}%` }} />
            <motion.span
              className="interval"
              style={{ left: `${left}%`, width: `${Math.max(right - left, 0.6)}%`, transformOrigin: origin }}
              initial={reduce ? false : { scaleX: 0 }}
              animate={{ scaleX: 1 }}
              transition={{ duration: 0.5, delay: Math.min(index * 0.02, 0.4), ease: [0.2, 0, 0, 1] }}
            />
            <span className={`mean ${v.ships ? "filled" : ""}`} style={{ left: `${x(v.gain_per_1k)}%` }} />
            {v.gain_per_1k < DOMAIN[0] && <span className="off-scale">{signed(v.gain_per_1k, 0)}</span>}
          </>
        ) : (
          <span className="not-replayed">not replayed: the classifier is sure it is not a synonym</span>
        )}
      </span>
      <span className={`shipped ${d.shipped ? "yes" : ""}`}>{d.shipped ? kindName[d.shipped.kind] : "nothing"}</span>
    </Tip>
  );
}

function RowTip({ d }: { d: DecisionRow }) {
  return (
    <>
      <strong>
        {d.a} / {d.b}: {truthLabel[d.truth]?.toLowerCase()}
      </strong>
      <div className="tip-row">
        <span>Confidence merchants see today</span>
        <span>{Math.round(100 * d.confidence)}</span>
      </div>
      {d.tried.length === 0 && <div>Not replayed.</div>}
      {d.tried.map((t) => (
        <div className="tip-row" key={ruleText(t.rule)}>
          <span>{ruleText(t.rule)}</span>
          <span>
            {signed(t.gain_per_1k, 2)} ({signed(t.lower, 2)} to {signed(t.upper, 2)}) {t.ships ? "ships" : "held back"}
          </span>
        </div>
      ))}
    </>
  );
}
