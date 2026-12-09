import { pct } from "../../shared/format";
import type { Results } from "../../shared/types";
import { PIPELINE, STATUS_QUO } from "../verdict/Verdict";

const KINDS: [string, string][] = [
  ["two_way", "Same thing, different word (sofa / couch)"],
  ["one_way", "Broad and specific (jacket / parka)"],
  ["substitute", "Alternatives (nike / adidas)"],
];

export function ByKind({ results }: { results: Results }) {
  const labels = Object.fromEntries(results.designs.map((d) => [d.name, d.label]));
  const cols = ["no_synonyms", STATUS_QUO, PIPELINE, "oracle"].filter((c) => results.satisfied_by_kind[c]);
  return (
    <section className="block" aria-labelledby="kinds-title">
      <h2 id="kinds-title">Sessions that found what they wanted, by kind of search</h2>
      <p className="lede">A substitute rule would help shoppers who wanted the other brand and hurt those who did not, so the right answer there is to change little.</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Shoppers searching for</th>
              {cols.map((c) => (
                <th key={c} className="num">{labels[c] ?? c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {KINDS.map(([k, name]) => (
              <tr key={k}>
                <td>{name}</td>
                {cols.map((c) => {
                  const v = results.satisfied_by_kind[c]?.[k];
                  return (
                    <td key={c} className="num">{v === undefined ? "—" : pct(v)}</td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
