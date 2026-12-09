import type { Claim } from "../../shared/types";
import { useData } from "../../shared/useData";
import { EmptyState, ErrorState, Skeleton } from "../../shared/ui/states";
import "./claims.css";

const noClaims = (c: Claim[]) => c.length === 0;

export function Claims() {
  const load = useData<Claim[]>("claims-heldout.json", noClaims);
  return (
    <section className="block" aria-labelledby="claims-title">
      <h2 id="claims-title">Claims written before the held-out run</h2>
      {load.state === "loading" && <Skeleton rows={5} label="Loading claims" />}
      {load.state === "error" && <ErrorState message={load.message} onRetry={load.retry} />}
      {load.state === "empty" && (
        <EmptyState title="The held-out stores have not been run">
          Claims are checked once, after <code>ssp heldout</code>.
        </EmptyState>
      )}
      {load.state === "ready" && (
        <>
          <p className="lede">
            {load.data.filter((c) => c.holds).length} of {load.data.length} hold on the held-out stores.
          </p>
          <ul className="claims">
            {load.data.map((c) => (
              <li key={c.id} className={c.holds ? "" : "fails"}>
                <span className="claim-mark" aria-hidden="true" />
                <span>{c.text}</span>
                <span className="muted">{c.holds ? "holds" : "fails"}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
