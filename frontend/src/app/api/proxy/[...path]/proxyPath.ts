export type ProxyPathValidationResult =
  | { ok: true; normalizedPath: string }
  | { ok: false; status: 400 | 403; detail: string };

function decodeSegmentSafely(segment: string): string | null {
  let current = segment;
  for (let i = 0; i < 3; i += 1) {
    try {
      const next = decodeURIComponent(current);
      if (next === current) {
        return current;
      }
      current = next;
    } catch {
      return null;
    }
  }
  return current;
}

export function validateProxyPath(pathSegments: string[]): ProxyPathValidationResult {
  const cleanSegments: string[] = [];

  for (const rawSegment of pathSegments) {
    if (rawSegment.includes("\\") || rawSegment.includes("\0")) {
      return { ok: false, status: 400, detail: "Invalid proxy path." };
    }

    const decoded = decodeSegmentSafely(rawSegment);
    if (decoded === null || decoded.includes("\\") || decoded.includes("\0")) {
      return { ok: false, status: 400, detail: "Invalid proxy path." };
    }

    const subParts = decoded.split("/").filter(Boolean);
    for (const part of subParts) {
      if (part === "." || part === ".." || part.includes("..")) {
        return { ok: false, status: 400, detail: "Path traversal is not permitted." };
      }
    }

    const trimmed = rawSegment.replace(/^\/+|\/+$/g, "");
    if (trimmed) {
      if (trimmed === "." || trimmed === ".." || trimmed.includes("..")) {
        return { ok: false, status: 400, detail: "Path traversal is not permitted." };
      }
      cleanSegments.push(trimmed);
    }
  }

  if (cleanSegments.length > 0 && cleanSegments[0].toLowerCase() === "cron") {
    return {
      ok: false,
      status: 403,
      detail: "Cron endpoints cannot be accessed through the application proxy.",
    };
  }

  const joined = cleanSegments.join("/");
  return {
    ok: true,
    normalizedPath: joined ? `${joined}/` : "",
  };
}
