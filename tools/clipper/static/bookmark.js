// The bookmark's code. It runs on the recipe page, so it is kept as plain text that can be
// read here in full. It opens /clip, waits for that window to say it is ready, and sends it
// the page's address, title, recipe data, and visible or selected text. It never reads cookies, storage
// or form values, and sends nothing anywhere else.
const BOOKMARK = `(() => {
  const APP = __APP__;
  const win = window.open(APP + "/clip", "_blank", "width=440,height=460");
  if (!win) { alert("Allow pop-ups on this page to clip it."); return; }
  const meta = (n) => (document.querySelector('meta[property="' + n + '"],meta[name="' + n + '"]') || {}).content || "";
  const region = document.querySelector("main,[role=main],article") || document.body;
  const canonical = document.querySelector('link[rel="canonical"]');
  const page = {
    page_url: location.href.slice(0, 2048),
    canonical_url: canonical ? canonical.href : "",
    title: (meta("og:title") || document.title).slice(0, 300),
    site: meta("og:site_name").slice(0, 100),
    structured_data: [...document.querySelectorAll('script[type="application/ld+json"]')].slice(0, 20).map((s) => (s.textContent || "").slice(0, 200000)),
    selected: String(getSelection()).length > 200 ? String(getSelection()).slice(0, 200000) : "",
    text: (region.innerText || "").slice(0, 200000),
  };
  const listen = (e) => {
    if (e.origin !== APP || e.source !== win || e.data !== "recipe-clip-ready") return;
    win.postMessage({ type: "recipe-clip", page }, APP);
    window.removeEventListener("message", listen);
  };
  window.addEventListener("message", listen);
})();`;

const bookmarkHref = (origin) =>
  "javascript:" + encodeURIComponent(BOOKMARK.replace("__APP__", JSON.stringify(origin)));
