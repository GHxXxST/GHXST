import { cloudflareTest } from "@cloudflare/vitest-plugin";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [
    cloudflareTest({
      wrangler: { configPath: "./wrangler.toml" },
      remoteBindings: false,
    }),
  ],
  test: {
    include: ["test/**/*.test.js"],
    testTimeout: 30000,
    hookTimeout: 30000,
  },
});
