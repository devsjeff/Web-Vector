"use client";

import { useEffect, useState } from "react";
import { errorText, py } from "./api";

type State<T> = { path: string | null; data: T | null; error: string | null };

/**
 * GET a FastAPI path and keep the result in state. `reload()` fetches again (after you changed something),
 * `setData()` patches the cached result without a round trip, `intervalMs` re-fetches while the tab is visible.
 * Pass `null` as the path to wait. State is only set inside promise callbacks, never synchronously in the effect.
 */
export function useApi<T>(path: string | null, intervalMs = 0) {
  const [tick, setTick] = useState(0);
  const [state, setState] = useState<State<T>>({ path: null, data: null, error: null });

  useEffect(() => {
    if (path === null) return;
    let alive = true;
    const run = () =>
      py.get<T>(path).then(
        (data) => {
          if (alive) setState({ path, data, error: null });
        },
        (e) => {
          if (alive) setState((s) => ({ path, data: s.path === path ? s.data : null, error: errorText(e) }));
        },
      );
    void run();
    if (!intervalMs) {
      return () => {
        alive = false;
      };
    }
    const id = setInterval(() => !document.hidden && void run(), intervalMs);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [path, tick, intervalMs]);

  const current = state.path === path;
  return {
    data: current ? state.data : null,
    error: current ? state.error : null,
    loading: path !== null && !current,
    reload: () => setTick((t) => t + 1),
    setData: (update: (previous: T | null) => T | null) => setState((s) => ({ ...s, data: update(s.data) })),
  };
}
