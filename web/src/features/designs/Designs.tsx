import { eur, pct } from "../../shared/format";
import type { Design, Results } from "../../shared/types";
import { Tip } from "../../shared/ui/Tip";
import { PIPELINE, STATUS_QUO } from "../verdict/Verdict";
import "./designs.css";

const tone = (name: string) => (name === PIPELINE ? "pipeline" : name === STATUS_QUO ? "status-quo" : "other");

/** Dot-and-interval plot: revenue differences are a few percent, so an axis from zero would hide them. */
export function Designs({ results }: { results: Results }) {
  const ds = [...results.designs].sort((a, b) => b.revenue_per_1k.mean - a.revenue_per_1k.mean);
  const lo = Math.min(...ds.map((d) => d.revenue_per_1k.lo));
  const hi = Math.max(...ds.map((d) => d.revenue_per_1k.hi));
  const step = hi - lo < 30000 ? 2000 : 5000;
  const min = step * Math.floor(lo / step);
  const max = step * Math.ceil(hi / step) + step;
  const x = (v: number) => (100 * (v - min)) / (max - min);
  return (
    <section className="block" aria-labelledby="designs-title">
      <h2 id="designs-title">Revenue per 1,000 search sessions, by design</h2>
      <p className="lede">Dots are the mean over stores; lines are 95% intervals. The axis does not start at zero.</p>
      <div className="designs" role="table" aria-label="Designs compared">
        <div className="designs-head" role="row">
          <span role="columnheader">Design</span>
          <span role="columnheader" className="designs-scale">
            <span>{eur(min)}</span>
            <span>{eur(max)}</span>
          </span>
          <span role="columnheader" className="num">Wrong rules</span>
          <span role="columnheader" className="num">Merchant min/month</span>
        </div>
        {ds.map((d) => (
          <Tip key={d.name} className={`designs-row ${tone(d.name)}`} tip={<DesignTip d={d} />}>
            <span role="cell" className="designs-label">{d.label}</span>
            <span role="cell" className="designs-track" aria-label={`${eur(d.revenue_per_1k.mean)} per 1,000 sessions`}>
              <span className="whisker" style={{ left: `${x(d.revenue_per_1k.lo)}%`, width: `${x(d.revenue_per_1k.hi) - x(d.revenue_per_1k.lo)}%` }} />
              <span className="dot" style={{ left: `${x(d.revenue_per_1k.mean)}%` }} />
              <span className="value" style={{ left: `calc(${x(d.revenue_per_1k.hi)}% + 10px)` }}>{eur(d.revenue_per_1k.mean)}</span>
            </span>
            <span role="cell" className={`num ${d.wrong > 0 ? "bad" : ""}`}>{d.wrong.toFixed(0)}</span>
            <span role="cell" className="num">{d.review_minutes.toFixed(1)}</span>
          </Tip>
        ))}
      </div>
    </section>
  );
}

function DesignTip({ d }: { d: Design }) {
  const rows: [string, string][] = [
    ["Revenue per 1,000 sessions", `${eur(d.revenue_per_1k.mean)} (${eur(d.revenue_per_1k.lo)} to ${eur(d.revenue_per_1k.hi)})`],
    ["Sessions that found it", pct(d.satisfied.mean)],
    ["Searches with no results", pct(d.zero_results.mean)],
    ["Rules shipped per store", d.rules.toFixed(1)],
    ["Right / acceptable / wrong", `${d.right} / ${d.acceptable} / ${d.wrong}`],
    ["True pairs left out", String(d.missed)],
  ];
  return (
    <>
      <strong>{d.label}</strong>
      {rows.map(([k, v]) => (
        <div className="tip-row" key={k}>
          <span>{k}</span>
          <span>{v}</span>
        </div>
      ))}
    </>
  );
}
