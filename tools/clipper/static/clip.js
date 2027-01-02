// The window the bookmark opens. Any site can open it and send it something, so nothing
// happens until a person presses the button.
const $ = (id) => document.getElementById(id);
let page = null;

window.addEventListener("message", (event) => {
  if (page || !window.opener || event.source !== window.opener) return;
  if (!event.data || event.data.type !== "recipe-clip" || typeof event.data.page !== "object") return;
  page = event.data.page;
  $("title").textContent = String(page.title || "Untitled");
  $("site").textContent = new URL(event.origin).hostname;
  $("message").textContent = "Claude will read this page's recipe and write a draft.";
  $("send").hidden = false;
  $("send").focus();
});

$("send").addEventListener("click", async () => {
  $("send").disabled = true;
  try {
    const reply = await fetch("/api/clips", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ page }),
    });
    const clip = await reply.json();
    if (!reply.ok) throw new Error(clip.error);
    $("send").hidden = true;
    $("message").textContent =
      clip.status === "stuck"
        ? `Saved, but it needs you: ${clip.error}`
        : "Saved. The draft is being written. You can close this window.";
  } catch (error) {
    $("message").textContent = error.message || "The clipper didn't answer. Is it running?";
    $("send").disabled = false;
  }
});

if (window.opener) window.opener.postMessage("recipe-clip-ready", "*");
setTimeout(() => {
  if (!page)
    $("message").textContent =
      "This page didn't send anything. Copy the recipe and paste it on the review page.";
}, 4000);
