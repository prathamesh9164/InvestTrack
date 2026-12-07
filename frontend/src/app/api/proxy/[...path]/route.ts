import { NextRequest, NextResponse } from "next/server";
import { validateProxyPath } from "./proxyPath";

const BACKEND_API_URL = (
  process.env.BACKEND_API_URL ??
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  "http://127.0.0.1:8000/api"
).replace(/\/+$/, "");

function stripCookieDomain(cookieHeader: string): string {
  return cookieHeader.replace(/;\s*Domain=[^;]+/gi, "");
}

function buildTargetUrl(normalizedPath: string, search: string): string {
  return `${BACKEND_API_URL}/${normalizedPath}${search}`;
}

async function handleProxy(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> }
): Promise<NextResponse> {
  const { path } = await context.params;
  const validation = validateProxyPath(path);
  if (!validation.ok) {
    return NextResponse.json({ detail: validation.detail }, { status: validation.status });
  }
  const targetUrl = buildTargetUrl(validation.normalizedPath, request.nextUrl.search);

  const forwardHeaders = new Headers();
  const passthroughHeaders = [
    "accept",
    "content-type",
    "cookie",
    "x-csrftoken",
    "x-api-key",
    "referer",
  ] as const;

  for (const headerName of passthroughHeaders) {
    const value = request.headers.get(headerName);
    if (value) {
      forwardHeaders.set(headerName, value);
    }
  }

  const origin = request.headers.get("origin") ?? request.nextUrl.origin;
  if (origin) {
    forwardHeaders.set("origin", origin);
  }

  const init: RequestInit = {
    method: request.method,
    headers: forwardHeaders,
    redirect: "manual",
  };

  if (!["GET", "HEAD", "OPTIONS"].includes(request.method)) {
    const bodyBytes = await request.arrayBuffer();
    if (bodyBytes.byteLength > 0) {
      init.body = bodyBytes;
    }
  }

  let upstream: Response;
  try {
    upstream = await fetch(targetUrl, init);
  } catch {
    return NextResponse.json(
      { detail: "Unable to reach InvestTrack backend service." },
      { status: 502 }
    );
  }

  const responseHeaders = new Headers();
  for (const headerName of ["content-type", "content-disposition", "location"] as const) {
    const value = upstream.headers.get(headerName);
    if (value) {
      responseHeaders.set(headerName, value);
    }
  }

  const setCookies = upstream.headers.getSetCookie?.() ?? [];
  for (const sc of setCookies) {
    responseHeaders.append("set-cookie", stripCookieDomain(sc));
  }

  if (upstream.status === 204 || upstream.status === 304) {
    return new NextResponse(null, { status: upstream.status, headers: responseHeaders });
  }

  const data = await upstream.arrayBuffer();
  return new NextResponse(data, {
    status: upstream.status,
    headers: responseHeaders,
  });
}

export const GET = handleProxy;
export const POST = handleProxy;
export const PUT = handleProxy;
export const PATCH = handleProxy;
export const DELETE = handleProxy;
export const OPTIONS = handleProxy;
