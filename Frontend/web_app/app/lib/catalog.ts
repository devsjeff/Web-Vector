"use client";

import { useEffect, useState } from "react";
import { py } from "./api";
import type { Catalog } from "./types";

// Tones, languages and relationship types come from the backend (GET /App/tones), so the dashboard and the
// assistant can never disagree about what exists. Fetched once per page load and shared by every component.
let cached: Catalog | null = null;
let inflight: Promise<Catalog> | null = null;

function load(): Promise<Catalog> {
  if (cached) return Promise.resolve(cached);
  inflight ??= py
    .get<Catalog>("/App/tones")
    .then((c) => (cached = c))
    .finally(() => {
      inflight = null;
    });
  return inflight;
}

export function useCatalog(): { catalog: Catalog | null; error: string | null } {
  const [catalog, setCatalog] = useState<Catalog | null>(cached);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (cached) return;
    let alive = true;
    load()
      .then((c) => alive && setCatalog(c))
      .catch((e: Error) => alive && setError(e.message));
    return () => {
      alive = false;
    };
  }, []);

  return { catalog, error };
}
