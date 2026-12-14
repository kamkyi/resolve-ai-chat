// Staff alerts: listens on /ws/staff/ and shows escalations as toasts with a sound.
(() => {
  const stack = document.getElementById("alert-stack");
  const badge = document.getElementById("escalation-badge");
  const detailUrl = document.currentScript.dataset.detailUrl; // ".../escalations/0/"
  if (!stack) return;

  const escalationUrl = id => detailUrl.replace(/0\/$/, `${id}/`);
  let audio;

  function beep(severity) {
    try {
      audio = audio || new AudioContext();
      const pattern = severity === "critical" ? [0, 0.25, 0.5] : [0];
      pattern.forEach(offset => {
        const osc = audio.createOscillator();
        const gain = audio.createGain();
        osc.type = "square";
        osc.frequency.value = severity === "critical" ? 880 : 660;
        gain.gain.setValueAtTime(0.15, audio.currentTime + offset);
        gain.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + offset + 0.2);
        osc.connect(gain).connect(audio.destination);
        osc.start(audio.currentTime + offset);
        osc.stop(audio.currentTime + offset + 0.2);
      });
    } catch { /* browsers block audio until the page has been clicked once */ }
  }

  function setBadge(delta) {
    if (!badge) return;
    const count = Math.max(0, (parseInt(badge.textContent, 10) || 0) + delta);
    badge.textContent = count;
    badge.classList.toggle("d-none", count === 0);
  }

  function showAlert(p) {
    const el = document.createElement("div");
    el.className = `alert shadow-lg alert-dismissible ${p.severity === "critical" ? "alert-critical" : "alert-high"}`;
    el.setAttribute("role", "alert");
    const title = document.createElement("div");
    title.className = "fw-bold mb-1";
    title.innerHTML = `<i class="bi bi-exclamation-octagon-fill me-1"></i>`;
    title.append(`${p.severity.toUpperCase()}: ${p.customer} · order #${p.order_id}`);
    const body = document.createElement("div");
    body.className = "small mb-2";
    body.textContent = p.message ? `“${p.message}”` : p.reason;
    const actions = document.createElement("div");
    actions.className = "d-flex gap-2";
    const open = document.createElement("a");
    open.className = `btn btn-sm ${p.severity === "critical" ? "btn-light" : "btn-dark"}`;
    open.href = escalationUrl(p.id);
    open.textContent = "Open chat";
    actions.append(open);
    if (p.phone) {
      const call = document.createElement("a");
      call.className = `btn btn-sm ${p.severity === "critical" ? "btn-outline-light" : "btn-outline-dark"}`;
      call.href = `tel:${p.phone}`;
      call.innerHTML = '<i class="bi bi-telephone"></i> ';
      call.append(p.phone);
      actions.append(call);
    }
    const close = document.createElement("button");
    close.type = "button";
    close.className = "btn-close";
    close.setAttribute("data-bs-dismiss", "alert");
    close.setAttribute("aria-label", "Close");
    el.append(title, body, actions, close);
    stack.prepend(el);
    if (p.severity !== "critical") setTimeout(() => el.remove(), 15000); // critical stays until dismissed
  }

  function showSecurity(p) {
    const el = document.createElement("div");
    el.className = "alert alert-dark shadow-lg alert-dismissible";
    el.setAttribute("role", "status");
    const title = document.createElement("div");
    title.className = "fw-bold mb-1";
    title.innerHTML = '<i class="bi bi-shield-lock-fill me-1"></i>';
    title.append(`${p.label} · ${p.customer} · order #${p.order_id}`);
    const body = document.createElement("div");
    body.className = "small";
    body.textContent = p.detail;
    const close = document.createElement("button");
    close.type = "button";
    close.className = "btn-close btn-close-white";
    close.setAttribute("data-bs-dismiss", "alert");
    el.append(title, body, close);
    stack.prepend(el);
    setTimeout(() => el.remove(), 12000);
  }

  function connect(delay = 1000) {
    const socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/staff/`);
    socket.onmessage = ({ data }) => {
      const { event, payload } = JSON.parse(data);
      if (event === "escalation.created") {
        setBadge(+1);
        showAlert(payload);
        beep(payload.severity);
        if (payload.severity === "critical") document.title = `🚨 ${document.title.replace(/^🚨 /, "")}`;
      } else if (event === "escalation.updated") {
        if (payload.status === "resolved") setBadge(-1);
        if (payload.severity === "critical" && payload.status === "open") { showAlert(payload); beep("critical"); }
      } else if (event === "security.event") {
        showSecurity(payload);
      } else if (event === "escalation.sla") {
        showAlert({ ...payload, reason: `Not acknowledged in time (${payload.shop})` });
        beep("critical");
      }
      document.dispatchEvent(new CustomEvent("staff:event", { detail: { event, payload } }));
    };
    socket.onopen = () => { delay = 1000; };
    socket.onclose = ({ code }) => {
      if (code !== 4403) setTimeout(() => connect(Math.min(delay * 2, 30000)), delay); // reconnect with backoff
    };
  }
  connect();
})();
