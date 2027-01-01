// Global one-way notification channel for the administrator-controlled account-service switch.
// It carries only enabled/disabled state; it has no peer identity, discovery, relay or node presence.
export class AccountServiceHub {
  constructor(ctx, env) {
    this.ctx = ctx;
    this.env = env;
  }

  async fetch(request) {
    const url = new URL(request.url);
    if (request.method === "POST" && url.pathname === "/state") {
      const body = await request.json();
      if (typeof body.enabled !== "boolean") {
        return Response.json({ error: "enabled must be boolean" }, { status: 422 });
      }
      const payload = JSON.stringify({
        type: "account_service_state",
        enabled: body.enabled,
        changed_at: body.changed_at || null
      });
      let delivered = 0;
      for (const socket of this.ctx.getWebSockets()) {
        try {
          socket.send(payload);
          delivered++;
        } catch (_) {
          try { socket.close(1011, "account service notification failed"); } catch (_) {}
        }
      }
      return Response.json({ delivered });
    }

    if (request.method === "GET" && url.pathname === "/events") {
      if ((request.headers.get("upgrade") || "").toLowerCase() !== "websocket") {
        return new Response("WebSocket upgrade required", { status: 426 });
      }
      const pair = new WebSocketPair();
      const [client, server] = Object.values(pair);
      this.ctx.acceptWebSocket(server);
      server.send(JSON.stringify({
        type: "account_service_state",
        enabled: url.searchParams.get("enabled") !== "false",
        changed_at: url.searchParams.get("changed_at") || null
      }));
      return new Response(null, { status: 101, webSocket: client });
    }

    return new Response("Not found", { status: 404 });
  }

  webSocketClose(socket, code, reason) {
    try { socket.close(code, reason); } catch (_) {}
  }
}
