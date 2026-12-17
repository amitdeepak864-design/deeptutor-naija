export const FRONTEND_HOST_HEADER = "x-deeptutor-frontend-host";
// NaijaTutor: real client IP for sign-up and demo-abuse limits. Set only from
// the first X-Forwarded-For hop when the operator declares a trusted reverse
// proxy (NAIJATUTOR_TRUST_PROXY_HEADERS=true); the backend accepts it only
// from the trusted frontend peer.
export const CLIENT_IP_HEADER = "x-naijatutor-client-ip";

const UNTRUSTED_FORWARD_HEADERS = [
  "connection",
  "upgrade",
  "forwarded",
  "x-forwarded-host",
  "x-forwarded-proto",
  "x-forwarded-for",
  "x-forwarded-port",
  "x-forwarded-server",
  "x-real-ip",
  "x-client-ip",
  "x-host",
  "x-original-host",
  FRONTEND_HOST_HEADER,
  CLIENT_IP_HEADER,
];

export function prepareBackendForwardHeaders(
  source: Headers,
  { allowWebSocketUpgrade = false }: { allowWebSocketUpgrade?: boolean } = {},
): Headers {
  // NextRequest.nextUrl.host is the Next server's bind address in standalone
  // and source deployments. The HTTP Host header carries the requested
  // frontend host through Next's proxy, including when TLS ends upstream.
  const frontendHost = source.get("host");
  const clientIp = trustedClientIp(source);
  const headers = new Headers(source);
  const connectionTokens = (headers.get("connection") || "")
    .split(",")
    .map((value) => value.trim().toLowerCase())
    .filter(Boolean);
  const isWebSocketUpgrade =
    allowWebSocketUpgrade &&
    connectionTokens.includes("upgrade") &&
    headers.get("upgrade")?.trim().toLowerCase() === "websocket";

  for (const name of [...UNTRUSTED_FORWARD_HEADERS, ...connectionTokens]) {
    headers.delete(name);
  }
  // Next applies this header set to the original upgrade request before
  // proxying it. Restore only the WebSocket handshake, not other hop-by-hop
  // headers named by the client in Connection.
  if (isWebSocketUpgrade) {
    headers.set("connection", "Upgrade");
    headers.set("upgrade", "websocket");
  }
  if (frontendHost) headers.set(FRONTEND_HOST_HEADER, frontendHost);
  if (clientIp) headers.set(CLIENT_IP_HEADER, clientIp);
  return headers;
}

function trustedClientIp(source: Headers): string {
  const trust = (process.env.NAIJATUTOR_TRUST_PROXY_HEADERS || "").trim().toLowerCase();
  if (trust !== "true" && trust !== "1") return "";
  const forwarded = source.get("x-forwarded-for") || source.get("x-real-ip") || "";
  const first = forwarded.split(",")[0]?.trim() || "";
  return /^[0-9a-fA-F:.]{2,45}$/.test(first) ? first : "";
}
