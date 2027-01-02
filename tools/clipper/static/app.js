// The review page. Everything from a recipe page or a draft is set as text, never as HTML.
const $ = (id) => document.getElementById(id);
const STATES = {
  waiting: "Waiting",
  drafting: "Writing",
  ready: "To review",
  stuck: "Needs you",
  accepted: "Accepted",
  discarded: "Discarded",
};
const FINISHED = ["accepted", "discarded"];
let clip = null; // the one on screen
let typed = false; // changed here since it was last saved
let saving = null;
let timer = 0;

async function call(path, body) {
  const options = body && {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  let reply;
  try {
    reply = await fetch(path, options || {});
  } catch {
    throw new Error("The clipper isn't answering. Start it with make clipper-up.");
  }
  const value = await reply.json();
  if (!reply.ok) throw new Error(value.error);
  return value;
}

function notice(text, bad = false) {
  $("notice").textContent = text;
  $("notice").className = bad ? "bad" : "";
  $("notice").hidden = !text;
}

const element = (tag, text, name) => {
  const made = document.createElement(tag);
  made.textContent = text;
  if (name) made.className = name;
  return made;
};

// --- the list

async function list() {
  const { clips } = await call("/api/clips");
  const shown = clips.filter((c) => $("done").checked || !FINISHED.includes(c.status));
  const at = document.activeElement?.dataset?.id;
  $("list").replaceChildren(
    ...shown.map((c) => {
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.href = `#${c.id}`;
      link.dataset.id = c.id;
      if (c.id === clip?.id) link.setAttribute("aria-current", "page");
      link.append(
        element("span", c.title),
        element("small", [STATES[c.status], c.site].filter(Boolean).join(" · "), c.status),
      );
      item.append(link);
      return item;
    }),
  );
  if (at) document.querySelector(`[data-id="${CSS.escape(at)}"]`)?.focus();
  return clips;
}

// --- one recipe

function group(title, lines, name) {
  if (!lines?.length) return [];
  const box = element("div", "", name);
  const items = document.createElement("ul");
  items.append(...lines.map((line) => element("li", line)));
  box.append(element("h3", title), items);
  return [box];
}

function findings() {
  const r = clip.review;
  $("findings").replaceChildren(
    ...(clip.error ? [element("p", clip.error, "bad")] : []),
    ...group("To mend before accepting", r?.problems, "bad"),
    ...(r?.problems.some((p) => /amount/.test(p))
      ? [element("p", "If you changed an amount on purpose, add a line to the recipe with both numbers, such as: -- changed: 200 g sugar, not 300 g", "hint")]
      : []),
    ...group("Claude wasn't sure", clip.status === "ready" ? clip.unsure : [], "warn"),
    ...group("You may already have it", r?.similar.map((s) => `${s.title} (${s.path})`), "warn"),
    ...group("Ingredient names new to the collection", r?.new_names, "plain"),
    ...(r && !r.problems.length
      ? [element("p", "Every check passed. Compare the steps with the page before you accept.", "good")]
      : []),
  );
  $("accept").disabled = !r || r.problems.length > 0 || typed;
}

function show(next) {
  clip = next;
  typed = false;
  const ready = clip.status === "ready";
  const open = ready || clip.status === "stuck";
  $("add").hidden = true;
  $("clip").hidden = false;
  $("title").textContent = clip.title;
  $("link").textContent = clip.source.site || clip.source.url;
  $("link").hidden = !clip.source.url;
  if (/^https:\/\//.test(clip.source.url)) $("link").href = clip.source.url;
  $("state").textContent = STATES[clip.status] + (clip.path ? `: ${clip.path}` : "");
  $("source").value = clip.source.text;
  $("source").readOnly = !open;
  $("draft-side").hidden = !clip.text;
  $("draft").value = clip.text;
  $("draft").readOnly = !ready;
  const folders = [...$("folder").options].map((o) => o.value);
  if (!folders.includes(clip.folder)) $("folder").prepend(new Option(clip.folder || "Choose", clip.folder));
  $("folder").value = clip.folder;
  $("slug").value = clip.slug;
  $("folder").disabled = $("slug").disabled = !ready;
  $("accept").hidden = !ready;
  $("discard").hidden = !open && clip.status !== "waiting";
  document.querySelector(".again").hidden = !open;
  $("note").value = clip.note;
  findings();
}

async function save() {
  clearTimeout(timer);
  if (saving) await saving;
  if (!typed || !clip) return;
  const mine = clip.id;
  const sent = { text: $("draft").value, folder: $("folder").value, slug: $("slug").value.trim() };
  typed = false;
  saving = call(`/api/clips/${mine}/keep`, sent)
    .then((kept) => {
      if (clip?.id !== mine) return;
      clip = kept;
      findings();
    })
    .catch((error) => {
      typed = true;
      throw error;
    })
    .finally(() => (saving = null));
  await saving;
}

function edited() {
  typed = true;
  $("accept").disabled = true;
  clearTimeout(timer);
  timer = setTimeout(() => save().catch((e) => notice(e.message, true)), 700);
}

async function open() {
  await save();
  const id = location.hash.slice(1);
  if (!id) {
    clip = null;
    $("add").hidden = false;
    $("clip").hidden = true;
  } else show(await call(`/api/clips/${id}`));
  await list();
}

const act = (work) => async (event) => {
  event?.preventDefault?.();
  const button = event?.submitter || event?.currentTarget;
  if (button?.tagName === "BUTTON") button.disabled = true;
  try {
    notice("");
    await work();
  } catch (error) {
    notice(error.message, true);
  } finally {
    if (button?.tagName === "BUTTON") button.disabled = false;
    if (clip && button?.id === "accept") findings();
  }
};

async function after(next, text) {
  show(await call(`/api/clips/${next.id}`));
  await list();
  notice(text);
}

$("form").addEventListener("submit", act(async () => {
  const made = await call("/api/clips", { url: $("url").value, text: $("text").value });
  $("form").reset();
  location.hash = made.id;
}));
$("accept").addEventListener("click", act(async () => {
  await save();
  const done = await call(`/api/clips/${clip.id}/accept`, {});
  await after(done, "Accepted and committed on its own branch. Run make recipes-pr to send it to GitHub.");
}));
$("discard").addEventListener("click", act(async () => {
  if (clip.text && !confirm(`Discard ${clip.title}?`)) return;
  typed = false;
  await after(await call(`/api/clips/${clip.id}/discard`, {}), "Discarded.");
}));
$("again").addEventListener("click", act(async () => {
  if (clip.text && clip.text !== clip.first && !confirm("Your edits to this draft will be replaced.")) return;
  const wanted = { source: $("source").value, note: $("note").value };
  typed = false;
  clearTimeout(timer);
  await after(await call(`/api/clips/${clip.id}/again`, wanted), "");
}));
$("new").addEventListener("click", () => (location.hash = ""));
$("done").addEventListener("change", act(list));
for (const id of ["draft", "folder", "slug"]) $(id).addEventListener("input", edited);
window.addEventListener("hashchange", act(open));
window.addEventListener("beforeunload", (event) => typed && event.preventDefault());

// What is being written changes by itself; what a person is editing never does.
setInterval(async () => {
  try {
    const clips = await list();
    const now = clips.find((c) => c.id === clip?.id);
    if (now && now.status !== clip.status && ["waiting", "drafting"].includes(clip.status))
      show(await call(`/api/clips/${clip.id}`));
  } catch (error) {
    notice(error.message, true);
  }
}, 2000);

act(async () => {
  $("bookmark").href = bookmarkHref(location.origin);
  const { folders } = await call("/api/house");
  $("folder").replaceChildren(...folders.map((f) => new Option(f, f)));
  await open();
})();
$("bookmark").addEventListener("click", (event) => {
  event.preventDefault();
  notice("Drag it to your bookmarks bar. It works on the recipe's own page.");
});
