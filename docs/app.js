const $ = (id) => document.getElementById(id);
const esc = (value) =>
  String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
let timer;
function toast(message) {
  $("toast").textContent = message;
  $("toast").hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => ($("toast").hidden = true), 2800);
}
function download(name, body, mime = "application/json") {
  const a = document.createElement("a"),
    url = URL.createObjectURL(new Blob([body], { type: mime }));
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

const v = $("v"),
  sample = ["Contrast", "Balance", "Repetition", "Proximity"];
let blob = null,
  frames = [],
  busy = false;
function time(t) {
  return [Math.floor(t / 3600), Math.floor(t / 60) % 60, Math.floor(t) % 60]
    .map((x) => String(x).padStart(2, "0"))
    .join(":");
}
const canvas = document.createElement("canvas"),
  ctx = canvas.getContext("2d", { willReadFrequently: true });
function snap(width) {
  canvas.width = width;
  canvas.height = Math.round((width * v.videoHeight) / v.videoWidth);
  ctx.drawImage(v, 0, 0, width, canvas.height);
}
function shot(label) {
  snap(550);
  return {
    t: +v.currentTime.toFixed(2),
    label,
    src: canvas.toDataURL("image/jpeg", 0.84),
  };
}
function seek(t) {
  return new Promise((resolve, reject) => {
    if (Math.abs(v.currentTime - t) < 0.002 && v.readyState >= 2)
      return resolve();
    let timer = setTimeout(() => {
      v.onseeked = null;
      reject(Error("Seek timed out"));
    }, 4500);
    v.onseeked = () => {
      clearTimeout(timer);
      v.onseeked = null;
      resolve();
    };
    v.currentTime = t;
  });
}
function draw() {
  frames.sort((a, b) => a.t - b.t);
  $("count").textContent =
    frames.length + (frames.length === 1 ? " frame" : " frames");
  $("print").disabled = $("json").disabled = !frames.length || busy;
  $("scenes").innerHTML =
    frames
      .map(
        (f, i) =>
          '<div class="item row"><button class="shot" data-jump="' +
          i +
          '" aria-label="Seek ' +
          time(f.t) +
          '"><img src="' +
          f.src +
          '" alt=""></button><div class="grow"><span class="time">' +
          time(f.t) +
          '</span><input maxlength="70" aria-label="Label ' +
          (i + 1) +
          '" data-label="' +
          i +
          '" value="' +
          esc(f.label) +
          '"></div><button class="noprint sm" data-del="' +
          i +
          '" aria-label="Remove ' +
          (i + 1) +
          '">×</button></div>',
      )
      .join("") || '<p class="mt">Scan or capture a frame to begin.</p>';
  $("timeline").innerHTML = frames
    .map(
      (f, i) =>
        '<button class="tick" data-jump="' +
        i +
        '" style="left:' +
        (100 * f.t) / v.duration +
        '%" aria-label="Seek ' +
        time(f.t) +
        '"></button>',
    )
    .join("");
}
document.addEventListener("input", (e) => {
  if ("label" in e.target.dataset)
    frames[+e.target.dataset.label].label = e.target.value;
});
document.addEventListener("click", (e) => {
  if (busy) return;
  let b = e.target.closest("button");
  if (!b) return;
  if ("jump" in b.dataset) {
    v.pause();
    v.currentTime = frames[+b.dataset.jump].t;
  }
  if ("del" in b.dataset) {
    frames.splice(+b.dataset.del, 1);
    draw();
  }
});
function lock(flag) {
  busy = flag;
  v.controls = !flag;
  $("progress").hidden = !flag;
  for (const key of [
    "load",
    "mark",
    "analyze",
    "example",
    "print",
    "json",
    "threshold",
  ])
    $(key).disabled = flag;
  $("scenes").inert = flag;
}
async function scan() {
  if (!Number.isFinite(v.duration) || v.readyState < 2 || busy) return;
  v.pause();
  lock(true);
  $("hint").textContent = "Comparing sampled frames locally…";
  let prev = null,
    found = [];
  const step = Math.max(0.5, v.duration / 240),
    start = v.currentTime;
  try {
    for (let t = 0; t < v.duration - 0.02; t += step) {
      await seek(t);
      snap(48);
      const pix = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
      let sum = 0;
      if (prev)
        for (let i = 0; i < pix.length; i += 4)
          sum +=
            Math.abs(pix[i] - prev[i]) +
            Math.abs(pix[i + 1] - prev[i + 1]) +
            Math.abs(pix[i + 2] - prev[i + 2]);
      if (
        !prev ||
        (sum / (pix.length * 0.75 * 255)) * 100 > +$("threshold").value
      )
        found.push(
          shot(
            !blob
              ? sample[Math.floor(t / 4)] || "Slide"
              : "Scene " + (found.length + 1),
          ),
        );
      prev = pix;
      $("progress").value = (t / v.duration) * 100;
    }
    frames = found;
    await seek(start);
    $("hint").textContent =
      "Reviewed every " +
      step.toFixed(2) +
      "s. Check short transitions manually. Scanning again replaces this list.";
  } catch {
    $("hint").textContent =
      "Scan incomplete. Try another video or capture frames individually.";
  } finally {
    lock(false);
    draw();
  }
}
function loaded() {
  $("info").textContent =
    time(v.duration) + "  /  " + v.videoWidth + " × " + v.videoHeight;
  lock(false);
  draw();
  if (!blob) scan();
}
v.onloadeddata = loaded;
v.onerror = () => {
  lock(false);
  $("hint").textContent =
    "Unsupported video. Choose a local file supported by this browser.";
};
$("load").onclick = () => $("file").click();
function openFile(file) {
  if (blob) URL.revokeObjectURL(blob);
  blob = file ? URL.createObjectURL(file) : null;
  frames = [];
  v.src = blob || sampleURL;
  $("name").textContent = file?.name || "Design notes";
  $("hint").textContent =
    "Your video stays on this device. Scan replaces the list.";
  draw();
}
$("file").onchange = (e) => {
  if (e.target.files.length) openFile(e.target.files[0]);
  e.target.value = "";
};
$("example").onclick = () => openFile(null);
$("analyze").onclick = scan;
$("threshold").oninput = (e) => ($("val").textContent = e.target.value);
$("mark").onclick = () => {
  if (v.readyState < 2) return;
  v.pause();
  if (frames.some((f) => Math.abs(f.t - v.currentTime) < 0.05))
    return toast("Already captured");
  frames.push(shot("Manual frame"));
  draw();
};
$("json").onclick = () =>
  download(
    "storyboard.json",
    JSON.stringify(
      frames.map((f) => ({ seconds: f.t, label: f.label })),
      null,
      2,
    ),
  );
$("print").onclick = () => window.print();
let sampleURL;
lock(true);
fetch("design.webm")
  .then((r) => {
    if (!r.ok) throw Error();
    return r.blob();
  })
  .then((file) => {
    sampleURL = URL.createObjectURL(file);
    openFile(null);
  })
  .catch(() => {
    lock(false);
    $("hint").textContent = "Sample unavailable. Open a local clip.";
  });
