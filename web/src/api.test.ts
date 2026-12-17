import { afterEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, csrfToken } from "./api";

describe("csrfToken", () => {
  it("reads the CSRF cookie among others", () => {
    expect(csrfToken("a=1; castrum_csrf=abc%2D1; b=2")).toBe("abc-1");
    expect(csrfToken("a=1")).toBe("");
  });
});

describe("request", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("sends the CSRF header with changes and turns errors into ApiError", async () => {
    document.cookie = "castrum_csrf=token123";
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ error: { code: "wrong_code", message: "The code is not correct." } }), {
        status: 400,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const error = (await api.post("/api/auth/code", { code: "1" }).catch((caught) => caught)) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.code).toBe("wrong_code");
    expect(error.message).toBe("The code is not correct.");
    const [, options] = fetchMock.mock.calls[0];
    expect(options.headers["X-CSRF-Token"]).toBe("token123");
    expect(options.credentials).toBe("same-origin");
  });

  it("sends no CSRF header with reads", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await api.get("/api/me");
    expect(fetchMock.mock.calls[0][1].headers["X-CSRF-Token"]).toBeUndefined();
  });
});
