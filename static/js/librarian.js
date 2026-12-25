/* The librarian's desk. The server renders every message, so this only sends, waits and inserts. */
(() => {
  document.querySelectorAll("[data-librarian-once]").forEach((form) => {
    form.addEventListener("submit", () => {
      const button = form.querySelector("button[type=submit]");
      button.disabled = true;
      button.textContent = button.dataset.busy;
    });
  });
  window.addEventListener("pageshow", (event) => { if (event.persisted) window.location.reload(); });

  if (["#card", "#key"].includes(window.location.hash)) {
    document.querySelector(window.location.hash)?.setAttribute("open", "");
  }

  const desk = document.querySelector("[data-librarian]");
  if (!desk) return;
  const thread = desk.querySelector("#librarian-thread");
  const form = desk.querySelector("[data-librarian-ask]");
  const input = form.querySelector("textarea");
  const submit = form.querySelector("button[type=submit]");
  const review = desk.querySelector("[data-librarian-review]");
  const left = desk.querySelector("[data-librarian-left]");
  const error = desk.querySelector("[data-librarian-error]");

  function showLast() { thread.scrollTop = thread.lastElementChild?.offsetTop - thread.offsetTop || 0; }

  function addMine(text) {
    desk.querySelector("[data-librarian-empty]")?.remove();
    const article = document.createElement("article");
    article.className = "memory-message memory-message-user";
    const label = document.createElement("span");
    label.textContent = "YOU";
    const body = document.createElement("p");
    body.className = "librarian-text";
    body.textContent = text;
    article.append(label, body);
    thread.append(article);
    showLast();
    return article;
  }

  async function send(path, text, body) {
    if (submit.disabled) return;
    error.textContent = "";
    const mine = addMine(text);
    submit.disabled = true;
    if (review) review.disabled = true;
    submit.textContent = "Reading…";
    try {
      const response = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "The librarian could not answer.");
      thread.insertAdjacentHTML("beforeend", payload.html);
      showLast();
      if (left.textContent.includes("left today")) left.textContent = `${payload.turns_left} questions left today`;
      if (path.endsWith("/review")) review.remove();
    } catch (failure) {
      mine.remove();
      if (path.endsWith("/ask")) input.value = text;
      error.textContent = failure.message;
    } finally {
      submit.disabled = false;
      if (review) review.disabled = false;
      submit.textContent = "Ask";
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const question = input.value.trim();
    if (!question || submit.disabled) return;
    input.value = "";
    send("/librarian/ask", question, {question});
  });
  review?.addEventListener("click", () => send("/librarian/review", "Review my week of reading.", {}));
  showLast();
})();
