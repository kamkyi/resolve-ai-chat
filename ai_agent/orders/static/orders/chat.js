// Support chat: posts to /api/chat/ and renders the agent's Server-Sent Events stream.
(() => {
  const chat = document.getElementById("chat");
  if (!chat) return;

  const messages = document.getElementById("chat-messages");
  const form = document.getElementById("chat-form");
  const input = document.getElementById("chat-input");
  const button = form.querySelector("button");
  const csrfToken = form.querySelector("[name=csrfmiddlewaretoken]").value;
  const { orderId, chatUrl } = chat.dataset;

  const TOOL_LABELS = {
    get_order_details: "Looking up order details…",
    get_refund_history: "Checking refund history…",
    check_delivery_status: "Checking delivery status…",
  };

  const scrollDown = () => { messages.scrollTop = messages.scrollHeight; };

  function addBubble(text, from) {
    const bubble = document.createElement("div");
    bubble.className = "chat-bubble rounded-3 px-3 py-2 small " +
      (from === "user" ? "bg-primary text-white align-self-end" : "bg-light align-self-start");
    bubble.textContent = text;
    messages.appendChild(bubble);
    scrollDown();
    return bubble;
  }

  function addStatus(text) {
    const line = document.createElement("div");
    line.className = "chat-status text-secondary align-self-start";
    line.innerHTML = '<i class="bi bi-gear me-1"></i>';
    line.append(text);
    messages.appendChild(line);
    scrollDown();
  }

  // Parse "data: {...}\n\n" frames out of the streamed response body.
  async function* readEvents(response) {
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const frames = buffer.split("\n\n");
      buffer = frames.pop();
      for (const frame of frames) {
        const data = frame.split("\n").filter(l => l.startsWith("data:")).map(l => l.slice(5)).join("");
        if (data) yield JSON.parse(data);
      }
    }
  }

  async function ask(text) {
    const reply = addBubble("Thinking…", "bot");
    reply.classList.add("text-secondary", "fst-italic");
    let started = false;

    const response = await fetch(chatUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
      body: JSON.stringify({ order_id: Number(orderId), message: text }),
    });
    if (!response.ok) {
      const err = await response.json().catch(() => ({}));
      throw new Error(err.error || `Request failed (${response.status})`);
    }

    for await (const event of readEvents(response)) {
      if (event.type === "tool_call") {
        addStatus(TOOL_LABELS[event.name] || `Using ${event.name}…`);
        messages.appendChild(reply); // keep the reply bubble below the status lines
      } else if (event.type === "token") {
        if (!started) {
          started = true;
          reply.textContent = "";
          reply.classList.remove("text-secondary", "fst-italic");
        }
        reply.textContent += event.text;
      } else if (event.type === "error") {
        throw new Error(event.message);
      }
      scrollDown();
    }
    if (!started) reply.remove();
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    const text = input.value.trim();
    if (!text) return;

    addBubble(text, "user");
    input.value = "";
    input.disabled = button.disabled = true;
    try {
      await ask(text);
    } catch (err) {
      messages.querySelectorAll(".fst-italic").forEach(el => el.remove());
      const bubble = addBubble(err.message || "Sorry, something went wrong.", "bot");
      bubble.classList.add("text-danger");
    } finally {
      input.disabled = button.disabled = false;
      input.focus();
    }
  });
})();
