# Ae account API Pages gateway

This is an alternate public ingress for the existing `ae-cloud-account-api`
Worker. It does not implement account logic, store credentials, or create a
second database. A Cloudflare Pages Service binding forwards the incoming
request internally to the existing Worker.

The intent is to provide an alternate hostname because public measurements
show `workers.dev` is blocked on many mainland-China networks. `pages.dev`
is also inconsistently reachable, so this gateway is experimental until the
target OPPO / China network confirms it can open `/health`.

## Deployment

The GitHub Actions workflow creates and deploys two Pages projects using the
same advanced-mode `dist/_worker.js` entrypoint:

- Primary: `https://ae-account-api-gateway.pages.dev`
- Alternate: `https://ae-account-api-gateway-alt.pages.dev`

Both projects use the same fixed `ACCOUNT_API` Service binding to the existing
Worker. They are separate HTTPS hostnames, not separate account backends. The
workflow uses a Cloudflare API token with Pages Write / Edit permissions in
addition to the existing Worker deployment permissions.

The Pages Function binds `ACCOUNT_API` to the existing Worker
`ae-cloud-account-api`. All account routes, D1 data, Durable Objects,
password handling, JWTs and ban logic remain on the original Worker.

The gateway is **two-way**, not a one-way notification relay: it forwards the
incoming HTTP method, path, query, headers and request body to the Worker, then
returns the Worker response status, headers and body to the app. The same
transparent pass-through preserves WebSocket upgrade metadata and the live
full-duplex connection where the upstream route uses WebSockets. It does not
rewrite login/register payloads or add a second authentication step.

## Mainland China and free fallback transport

The Android account client uses direct Cloudflare HTTPS first. If direct access
fails, it can try a packaged, periodically refreshed list of mainland-China
HTTP CONNECT / SOCKS5 candidates. The build-time bootstrap now includes live China-filtered feeds from
JustFreeProxies and ProxySpace (HTTP CONNECT and SOCKS5), alongside the
existing China-only GitHub feeds. The list is refreshed by the APK workflow
and bundled so first launch does not depend on reaching GitHub from the user's
network.

This is a best-effort, zero-subscription fallback, not a guarantee that every
China Mobile / China Unicom / China Telecom route will work. Public proxy
operators are independent third parties; nodes can disappear or be blocked
without notice. The client must probe the actual Cloudflare `/health` route
before use, keep TLS certificate verification enabled, and never send account
POST bodies until a working TLS tunnel has been selected. Account data remains
on the same Cloudflare Worker and D1 database.

## Safety and validation

- Requests are forwarded only to the fixed Service binding; this is not an
  open proxy and does not accept a client-supplied upstream URL.
- HTTPS termination remains at Cloudflare. The Android clients must continue
  validating the Pages hostname certificate and preserve the authenticated
  account API request semantics.
- `GET /health` and `/health/deep` must return the same Worker health response
  through both hostnames before either APK uses them.
- Two `pages.dev` hostnames improve hostname redundancy only; they still share
  Cloudflare infrastructure and may both be blocked or unstable on a given
  mainland ISP. A custom domain or independently hosted domestic HTTPS ingress
  would be a separate future option.
- No registration or login POST is replayed by this gateway.
- A successful GitHub deployment is not proof of mainland reachability.
  Validate the Pages hostname from the target China network before switching
  either APK to it.
