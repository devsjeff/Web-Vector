import type { NextConfig } from "next";
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";

const nextConfig: NextConfig = {
  // The app lives in this folder and has its own node_modules. Saying so stops Next from guessing a workspace root
  // from stray package-lock.json files higher up (which printed two long warnings on every start).
  turbopack: {
    root: dirname(fileURLToPath(import.meta.url)),
  },
};

export default nextConfig;
