import { defineConfig } from "vitest/config";

// Page tests: server components rendered in jsdom with recorded pipeline answers (test/fixtures, see pipeline/tests/test_admin_fixtures.py).
export default defineConfig({
  esbuild: { jsx: "automatic" }, // @f1/ui has no tsconfig of its own
  test: { environment: "jsdom", include: ["test/**/*.test.tsx"], setupFiles: ["test/setup.tsx"] },
});
