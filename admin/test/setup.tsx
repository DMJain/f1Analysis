import { act, cleanup, render } from "@testing-library/react";
import { Suspense, type ReactNode } from "react";
import { afterEach, vi } from "vitest";

// Next's router-bound pieces are replaced by plain ones: the tests render pages outside a Next server.
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: ReactNode }) => <a href={href} {...rest}>{children}</a>,
}));
vi.mock("next/navigation", () => ({ redirect: vi.fn(), useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }) }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

type Answers = Record<string, unknown>;

/** Serve recorded pipeline answers by path; a path not recorded answers 404, as the pipeline does for a section a run lacks. */
export function serve(...answers: Answers[]) {
  const all: Answers = Object.assign({}, ...answers);
  const fetch = vi.fn(async (url: string) => {
    const path = String(url).replace(/^https?:\/\/[^/]+/, "");
    return path in all
      ? new Response(JSON.stringify(all[path]), { status: 200, headers: { "content-type": "application/json" } })
      : new Response(`no ${path}`, { status: 404 });
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

/** Render an async server component: await it, mount what it returned, and let nested async server components (e.g. the
 * settings' AI roles) resolve inside act. */
export async function page(element: Promise<ReactNode>) {
  const tree = await element;
  let out: ReturnType<typeof render>;
  await act(async () => { out = render(<Suspense>{tree}</Suspense>); });
  return out!;
}
