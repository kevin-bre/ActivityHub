// Sends messages without reloading and asks for new ones every three seconds
const list = document.getElementById("messages");
const compose = document.getElementById("compose");
let loading = false;

function scrollToEnd() {
  list.scrollTop = list.scrollHeight;
}

async function loadNewMessages() {
  // Two requests at the same time would show the same message twice
  if (loading || document.hidden) return;
  loading = true;
  try {
    const after = list.lastElementChild?.dataset.id ?? 0;
    const response = await fetch(`${list.dataset.url}?after=${after}`);
    if (response.ok && !response.redirected) {
      const html = (await response.text()).trim();
      const atEnd = list.scrollHeight - list.scrollTop - list.clientHeight < 80;
      if (html) list.insertAdjacentHTML("beforeend", html);
      if (html && atEnd) scrollToEnd();
    }
  } catch {
    // No connection at the moment, the next round tries again
  } finally {
    loading = false;
  }
}

compose?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = compose.querySelector("button");
  if (!compose.text.value.trim() || button.disabled) return;
  button.disabled = true;
  try {
    const response = await fetch(location.href, { method: "POST", body: new FormData(compose) });
    if (!response.ok) throw new Error(response.status);
    compose.text.value = "";
    scrollToEnd();
    await loadNewMessages();
  } catch {
    alert("Die Nachricht konnte nicht gesendet werden.");
  } finally {
    button.disabled = false;
    compose.text.focus();
  }
});

// Enter sends, Shift+Enter starts a new line. On touch keyboards Enter stays a new line.
compose?.text.addEventListener("keydown", (event) => {
  const hasKeyboard = matchMedia("(pointer: fine)").matches;
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && hasKeyboard) {
    event.preventDefault();
    compose.requestSubmit();
  }
});

scrollToEnd();
setInterval(loadNewMessages, 3000);
document.addEventListener("visibilitychange", loadNewMessages);
