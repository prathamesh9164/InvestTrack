import assert from "node:assert/strict";
import test from "node:test";
import { validateProxyPath } from "./proxyPath.ts";

test("allows valid API paths and normalizes trailing slash", () => {
  assert.deepEqual(validateProxyPath(["portfolio", "summary"]), {
    ok: true,
    normalizedPath: "portfolio/summary/",
  });
  assert.deepEqual(validateProxyPath(["auth", "status"]), {
    ok: true,
    normalizedPath: "auth/status/",
  });
  assert.deepEqual(validateProxyPath(["sips", "123", "generate-installments"]), {
    ok: true,
    normalizedPath: "sips/123/generate-installments/",
  });
});

test("rejects path traversal segments with 400", () => {
  for (const segs of [
    ["..", "admin"],
    ["portfolio", "..", "cron"],
    ["."],
    ["a..b"],
  ]) {
    const res = validateProxyPath(segs);
    assert.equal(res.ok, false);
    if (!res.ok) assert.equal(res.status, 400);
  }
});

test("rejects encoded and double-encoded traversal attempts with 400", () => {
  for (const segs of [
    ["%2e%2e", "admin"],
    ["%252e%252e", "cron"],
    ["portfolio", "%2e%2e%2fadmin"],
    ["%ZZ"],
  ]) {
    const res = validateProxyPath(segs);
    assert.equal(res.ok, false);
    if (!res.ok) assert.equal(res.status, 400);
  }
});

test("rejects backslash traversal attempts with 400", () => {
  for (const segs of [
    ["..\\admin"],
    ["portfolio\\..\\cron"],
    ["%5c.."],
  ]) {
    const res = validateProxyPath(segs);
    assert.equal(res.ok, false);
    if (!res.ok) assert.equal(res.status, 400);
  }
});

test("blocks /cron/ endpoints at the proxy layer with 403", () => {
  for (const segs of [
    ["cron", "sync-mf-navs"],
    ["CRON", "generate-daily-snapshot"],
    ["cron"],
  ]) {
    const res = validateProxyPath(segs);
    assert.equal(res.ok, false);
    if (!res.ok) assert.equal(res.status, 403);
  }
});
