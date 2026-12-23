const timer = document.querySelector("#timer");
const period = 240000;
let due = 0;
let busy = false;

async function check() {
  busy = true;
  due = Date.now() + period;
  timer.textContent = "Checking";
  let result;
  try {
    const response = await fetch("/api/health", {signal: AbortSignal.timeout(35000)});
    result = await response.json();
    if (!Number.isFinite(result.at) || !Number.isFinite(result.ms)) throw Error();
  } catch {
    result = {state: "Check failed", at: Date.now()};
  }
  document.querySelector("h1").textContent = result.state;
  document.querySelector("article").style.setProperty("--pulse",
    result.state === "Healthy" ? "#82d7ab" : "#ff978a");
  document.querySelector("#at").textContent = new Date(result.at).toLocaleTimeString();
  document.querySelector("#http").textContent = result.http ?? "?";
  document.querySelector("#ms").textContent = result.ms == null ? "?" : result.ms + " ms";
  busy = false;
  tick();
}

function tick() {
  if (busy) return;
  const seconds = Math.ceil((due - Date.now()) / 1000);
  if (seconds <= 0) return check();
  timer.textContent = "Next in " + Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

tick();
setInterval(tick, 1000);
document.addEventListener("visibilitychange", tick);
