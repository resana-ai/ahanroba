import { afterEach, expect, test, vi } from "vitest";

const baseUrl = "https://ahanroba.resana.test/api";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.resetModules();
  document.documentElement.lang = "";
});

test("a read preserves the locale without creating a random middleware id", async () => {
  document.documentElement.lang = "fa";
  const receive = vi.fn(async (request: Request) => {
    expect(request.headers.get("Accept-Language")).toBe("fa");
    expect(request.headers.get("Idempotency-Key")).toBeNull();
    return Response.json([]);
  });
  vi.stubGlobal("fetch", receive);
  const { api } = await import("./client");
  const random = vi.spyOn(Math, "random");
  const result = await api.GET("/v1/pools", { baseUrl });
  expect(random).not.toHaveBeenCalled();
  expect(receive).toHaveBeenCalledOnce();
  expect(result.data).toEqual([]);
});

test("an explicit write key survives and a failed request exposes a typed error", async () => {
  const receive = vi.fn(async (request: Request) => {
    expect(request.headers.get("Accept-Language")).toBe("en");
    expect(request.headers.get("Idempotency-Key")).toBe("original");
    return Response.json({ type: "errors/duplicate", detail: "Already exists" }, { status: 409 });
  });
  vi.stubGlobal("fetch", receive);
  const { api } = await import("./client");
  await expect(
    api.POST("/v1/pools", {
      baseUrl,
      params: { header: { "Idempotency-Key": "original" } },
      body: { name: "Research", visibility: "private", shared_with_hiring_managers: false },
    }),
  ).rejects.toMatchObject({ status: 409, slug: "duplicate", message: "Already exists" });
  expect(receive).toHaveBeenCalledOnce();
});
