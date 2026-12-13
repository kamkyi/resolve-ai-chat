// Live takeover: staff see the customer's messages as they arrive and reply in real time.
(() => {
  const root = document.getElementById("takeover");
  if (!root) return;
  const list = document.getElementById("takeover-messages");
  const form = document.getElementById("takeover-form");
  const input = document.getElementById("takeover-input");
  const modeBadge = document.getElementById("mode-badge");
  const { conversationId, replyUrl } = root.dataset;
  const seen = new Set();

  const scrollDown = () => { list.scrollTop = list.scrollHeight; };
  scrollDown();

  function addMessage({ id, role, content, sender }) {
    if (id && seen.has(id)) return;
    if (id) seen.add(id);
    const bubble = document.createElement("div");
    const styles = { user: "bg-light align-self-start", staff: "bg-primary text-white align-self-end" };
    bubble.className = `rounded-3 px-3 py-2 small ${styles[role] || "bg-staff-soft align-self-end"}`;
    bubble.style.cssText = "max-width:85%; white-space:pre-wrap";
    const who = document.createElement("div");
    who.className = "fw-semibold small opacity-75";
    who.textContent = { user: sender || "Customer", staff: "You (shop)" }[role] || "AI assistant";
    bubble.append(who, content);
    list.appendChild(bubble);
    scrollDown();
  }

  function setMode(mode) {
    const human = mode === "human";
    modeBadge.className = `badge ms-auto ${human ? "bg-danger" : "text-bg-secondary"}`;
    modeBadge.textContent = human ? "You are handling this chat" : "AI is replying";
  }

  function connect(delay = 1000) {
    const socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/chat/${conversationId}/`);
    socket.onmessage = ({ data }) => {
      const { event, payload } = JSON.parse(data);
      if (event === "chat.message") addMessage(payload);
      if (event === "chat.mode") setMode(payload.mode);
    };
    socket.onopen = () => { delay = 1000; };
    socket.onclose = ({ code }) => {
      if (code !== 4403) setTimeout(() => connect(Math.min(delay * 2, 30000)), delay);
    };
  }
  connect();

  form?.addEventListener("submit", async event => {
    event.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    input.disabled = true;
    try {
      const body = new FormData(form);
      body.append("message", text);
      const response = await fetch(replyUrl, { method: "POST", body });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Couldn't send.");
      addMessage(data); // the socket echo is ignored thanks to the id
      input.value = "";
      setMode("human");
    } catch (err) {
      alert(err.message);
    } finally {
      input.disabled = false;
      input.focus();
    }
  });
})();
