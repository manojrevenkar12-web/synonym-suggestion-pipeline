import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { guessText, shownVerdict } from "./features/ledger/RuleLedger";
import type { DecisionRow, Design, Results } from "./shared/types";

const iv = (mean: number) => ({ mean, lo: mean - 500, hi: mean + 500 });
const design = (name: string, label: string, rev: number, wrong: number): Design => ({
  name, label, stores: 2, revenue_per_1k: iv(rev), satisfied: iv(0.9), zero_results: iv(0.05), first_query: 0.8,
  top3_irrelevant: 0.1, rules: 20, right: 10, acceptable: 5, wrong, missed: 3, review_minutes: name === "manual_review" ? 22.5 : 0,
});
const tried = (gain: number, ships: boolean) => ({ rule: { kind: "two_way" as const, a: "sofa", b: "couch" }, affected: 300, gain_per_1k: gain, lower: gain - 1, upper: gain + 1, ships });
const row = (a: string, b: string, truth: DecisionRow["truth"], t: ReturnType<typeof tried>[]): DecisionRow => ({
  a, b, truth, confidence: 0.4, probabilities: { none: 0.1, two_way: 0.8, one_way_ab: 0.05, one_way_ba: 0.05 },
  shipped: t.find((x) => x.ships)?.rule ?? null, tried: t,
});

const results: Results = {
  split: "heldout", stores: 12, sessions_per_store: 24000,
  designs: [design("no_synonyms", "No synonyms", 91000, 0), design("manual_review", "Merchant review", 91200, 30), design("platform", "Pipeline", 100700, 0), design("oracle", "Oracle", 100900, 0)],
  comparisons: { manual_review: { revenue_per_1k: { mean: 9500, lo: 7800, hi: 11300 } } },
  oracle_gain_captured: { mean: 0.98, lo: 0.9, hi: 1.05 },
  satisfied_by_kind: { platform: { two_way: 0.95, one_way: 0.9, substitute: 0.8 } },
  decisions: [row("sofa", "couch", "two_way", [tried(7.5, true)]), row("nike", "adidas", "substitute", [tried(-30, false)]), row("red", "blue", "unrelated", [])],
};

function serve(files: Record<string, unknown>) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const name = url.split("/").pop() as string;
    if (!(name in files)) return new Response("", { status: 404 });
    return new Response(JSON.stringify(files[name]), { status: 200 });
  }));
}

afterEach(() => vi.unstubAllGlobals());

describe("dashboard", () => {
  it("shows the verdict, designs and every mined pair", async () => {
    serve({ "heldout.json": results, "claims-heldout.json": [] });
    render(<App />);
    expect(await screen.findByText(/earned €9,500 more/)).toBeInTheDocument();
    expect(screen.getByText("Merchant review")).toBeInTheDocument();
    expect(screen.getByText("sofa / couch")).toBeInTheDocument();
    expect(screen.getByText(/not replayed/)).toBeInTheDocument();
  });

  it("filters the ledger by true relation and shows an empty state", async () => {
    serve({ "heldout.json": results });
    render(<App />);
    await screen.findByText("sofa / couch");
    fireEvent.click(screen.getByRole("tab", { name: /Alternatives/ }));
    expect(await screen.findByText("nike / adidas")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("sofa / couch")).not.toBeInTheDocument());
    fireEvent.click(screen.getByRole("tab", { name: /Broad and specific/ }));
    expect(await screen.findByText(/No pairs of this kind/)).toBeInTheDocument();
  });

  it("explains a missing held-out run and an unreadable file", async () => {
    serve({});
    render(<App />);
    expect(await screen.findByText(/held-out stores have not been run yet/)).toBeInTheDocument();
    vi.stubGlobal("fetch", vi.fn(async () => new Response("", { status: 500 })));
    fireEvent.click(screen.getByRole("tab", { name: "Dev stores" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("500");
  });

  it("names the classifier's guess with its direction", () => {
    expect(guessText("one_way_ba", "satchel", "bag")).toBe("one-way bag ⇒ satchel");
    expect(guessText("none", "a", "b")).toBe("not a synonym");
  });

  it("picks the shipped verdict, else the best one", () => {
    expect(shownVerdict(row("a", "b", "two_way", [tried(1, false), tried(3, true)]))?.gain_per_1k).toBe(3);
    expect(shownVerdict(row("a", "b", "two_way", [tried(-2, false), tried(1, false)]))?.gain_per_1k).toBe(1);
    expect(shownVerdict(row("a", "b", "two_way", []))).toBeNull();
  });
});
