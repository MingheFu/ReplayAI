const $ = (id) => document.getElementById(id);
const video = document.querySelector("video");
const modal = document.querySelector("dialog");
const stamp = (n) =>
  Math.floor(n / 60) + ":" + String(Math.floor(n % 60)).padStart(2, "0");
let library = [],
  stopAt = Infinity,
  request = 0;
const report = (e) => ($("status").textContent = e.message || e);

async function api(path, options) {
  const res = await fetch(path, options);
  if (!res.ok)
    throw Error(
      (await res.json().catch(() => ({})))?.detail ||
        "Request failed. Check the server log.",
    );
  return res.json();
}

async function refresh(id) {
  library = await api("/films");
  $("films").hidden = !library.length;
  if (!library.length) return;
  $("films").replaceChildren(...library.map((f) => new Option(f.name, f.id)));
  if (id) $("films").value = id;
  $("room").hidden = false;
  $("welcome").hidden = true;
  await openFilm();
}

async function openFilm() {
  const f = library.find((item) => item.id === $("films").value);
  video.src = "/films/" + f.id + "/video";
  stopAt = Infinity;
  $("q").value = "";
  $("period").replaceChildren(
    new Option("All periods", ""),
    ...f.periods.map((p) => new Option("P" + p, p)),
  );
  $("mode").value = f.periods.length || f.hasEvents ? "hybrid" : "visual";
  $("details").textContent =
    stamp(f.duration) +
    " duration · " +
    f.frames +
    " frames · sampled every " +
    f.step +
    "s";
  await search();
}

function selectMoment(r, button, play) {
  document.querySelector(".active")?.classList.remove("active");
  button.classList.add("active");
  $("title").textContent = r.title;
  $("stamp").textContent = "CLIP  /  " + stamp(r.start) + " – " + stamp(r.end);
  stopAt = r.end;
  video.currentTime = r.start;
  if (play) video.play().catch(report);
}

async function search() {
  const seq = ++request;
  const base = "/films/" + $("films").value;
  const params = new URLSearchParams({
    q: $("q").value,
    period: $("period").value,
    mode: $("mode").value,
  });
  video.pause();
  $("hits").replaceChildren();
  $("count").textContent = "Searching…";
  $("title").textContent = $("stamp").textContent = "";
  stopAt = Infinity;
  const rows = await api(base + "/search?" + params);
  if (seq !== request) return;
  $("count").textContent = rows.length + " clips";
  if (!rows.length)
    $("hits").textContent = "No matches. Try Visual or clear filters.";
  rows.forEach((r, i) => {
    const b = document.createElement("button");
    const img = document.createElement("img");
    img.src = base + "/frame/" + r.frame;
    img.alt = "";
    const text = document.createElement("div");
    text.textContent = r.title;
    const info = document.createElement("small");
    info.textContent = [stamp(r.at), r.period && "P" + r.period, ...r.evidence]
      .filter(Boolean)
      .join(" · ");
    text.append(info);
    b.append(img, text);
    b.onclick = () => selectMoment(r, b, true);
    $("hits").append(b);
    if (!i) selectMoment(r, b, false);
  });
}

async function index(path, body) {
  $("add").disabled = $("sample").disabled = true;
  try {
    report("Preparing film…");
    const job = await api(path, { method: "POST", body });
    while (true) {
      const s = await api("/jobs/" + job.id);
      if (s.state === "error") throw Error(s.error);
      if (s.state === "ready") break;
      report("Indexing frames · " + s.progress + "%");
      await new Promise((resolve) => setTimeout(resolve, 600));
    }
    report("");
    await refresh(job.id);
  } finally {
    $("add").disabled = $("sample").disabled = false;
  }
}

$("sample").onclick = () => index("/sample").catch(report);
$("add").onclick = () => modal.showModal();
$("close").onclick = () => modal.close();
$("upload").onsubmit = async (e) => {
  e.preventDefault();
  const data = new FormData(e.target);
  if ($("csv").files.length)
    data.set("csv_text", await $("csv").files[0].text());
  modal.close();
  index("/films", data).catch(report);
};
$("films").onchange = () => openFilm().catch(report);
$("search").onsubmit = (e) => {
  e.preventDefault();
  search().catch(report);
};
$("period").onchange = $("mode").onchange = () => search().catch(report);
video.ontimeupdate = () => {
  if (video.currentTime >= stopAt) {
    video.pause();
    stopAt = Infinity;
  }
};
$("full").onclick = () => {
  stopAt = Infinity;
  $("stamp").textContent = "FULL FILM";
  $("title").textContent = $("films").selectedOptions[0].text;
  document.querySelector(".active")?.classList.remove("active");
  video.currentTime = 0;
  video.play().catch(report);
};
refresh().catch(report);
