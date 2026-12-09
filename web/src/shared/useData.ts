import { useCallback, useEffect, useState } from "react";

export type Load<T> =
  | { state: "loading" }
  | { state: "error"; message: string; retry: () => void }
  | { state: "empty" }
  | { state: "ready"; data: T };

/** Fetches one generated JSON file from web/public/data. A missing file is "empty", not an error. */
export function useData<T>(file: string, isEmpty: (data: T) => boolean = () => false): Load<T> {
  const [load, setLoad] = useState<Load<T>>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((a) => a + 1), []);
  useEffect(() => {
    let live = true;
    setLoad({ state: "loading" });
    fetch(`${import.meta.env.BASE_URL}data/${file}`)
      .then(async (res) => {
        if (res.status === 404) {
          if (live) setLoad({ state: "empty" });
          return;
        }
        if (!res.ok) throw new Error(`The results file answered ${res.status}.`);
        const data = (await res.json()) as T;
        if (live) setLoad(isEmpty(data) ? { state: "empty" } : { state: "ready", data });
      })
      .catch((e: Error) => {
        if (live) setLoad({ state: "error", message: e.message || "The results could not be read.", retry });
      });
    return () => {
      live = false;
    };
  }, [file, attempt, retry, isEmpty]);
  return load;
}
