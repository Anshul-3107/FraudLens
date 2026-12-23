const endpoint = "https://fraudlens-production-b8753820.up.railway.app/api/health/";

module.exports = async function health(req, res) {
  if (req.method !== "GET") {
    res.setHeader("Allow", "GET");
    return res.status(405).end();
  }
    const start = Date.now();
    let state = "Unreachable";
    let http = null;
    try {
      const response = await fetch(endpoint, {
        headers: { Accept: "application/json" },
        redirect: "error",
        cache: "no-store",
        signal: AbortSignal.timeout(30000),
      });
      http = response.status;
      state = "Degraded";
      const body = await response.json();
      if (http === 200 && body.service === "fraudlens-backend" &&
          body.status === "ok" && body.database === "ok" && body.ml_models === "ok") {
        state = "Healthy";
      }
    } catch {
      // Keep response bodies and network details off the public status page.
    }
    const result = { at: start, ms: Date.now() - start, state, http };
    res.setHeader("Cache-Control", "public, max-age=0, s-maxage=30");
    return res.status(state === "Healthy" ? 200 : 503).json(result);
};
