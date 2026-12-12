// Placeholder chat UI. Replace `getReply` with a real call to the AI backend.
(() => {
  const chat = document.getElementById("chat");
  if (!chat) return;

  const messages = document.getElementById("chat-messages");
  const form = document.getElementById("chat-form");
  const input = document.getElementById("chat-input");
  const orderId = chat.dataset.orderId;

  function addMessage(text, from) {
    const bubble = document.createElement("div");
    bubble.className = "chat-bubble rounded-3 px-3 py-2 small " +
      (from === "user" ? "bg-primary text-white align-self-end" : "bg-light align-self-start");
    bubble.textContent = text;
    messages.appendChild(bubble);
    messages.scrollTop = messages.scrollHeight;
    return bubble;
  }

  async function getReply(message) {
    await new Promise(resolve => setTimeout(resolve, 700));
    return `(AI coming soon) You asked about order #${orderId}: "${message}"`;
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    const text = input.value.trim();
    if (!text) return;

    addMessage(text, "user");
    input.value = "";
    input.disabled = true;

    const typing = addMessage("Typing…", "bot");
    typing.classList.add("text-secondary", "fst-italic");
    try {
      typing.textContent = await getReply(text);
    } catch {
      typing.textContent = "Sorry, something went wrong.";
    } finally {
      typing.classList.remove("text-secondary", "fst-italic");
      input.disabled = false;
      input.focus();
    }
  });
})();
