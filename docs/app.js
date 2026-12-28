// VisionForge: finds the cuts in a video by comparing small copies of its frames.
// A second, hidden video does the scanning, so the player stays free meanwhile.
const $ = (id) => document.getElementById(id);
const esc = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );

const SAMPLE_LABELS = ["Contrast", "Balance", "Repetition", "Proximity"];
const v = $("v");
const probe = document.createElement("video");
probe.muted = true;
probe.playsInline = true;
probe.preload = "auto";

let url = null; // address of the clip in memory
let sampleURL = null;
let isSample = true;
let samples = []; // { t, change, src }: every compared frame
let manual = []; // { t, src }: frames captured by hand
let labels = new Map(); // time -> label typed by the user
let removed = new Set(); // times the user took out
let run = 0; // grows with each scan, so an old scan knows it is over
let scanning = false;
let picked = "";
let shown = new Set(); // frames already on the sheet, so only a new one flies in

/* ---------- time ---------- */
const pad = (n) => String(n).padStart(2, "0");
function clock(t, tenths = false) {
  const s = Math.max(0, Math.floor(t * 10 + 1e-6) / 10);
  const h = Math.floor(s / 3600);
  const base = `${h ? pad(h) + ":" : ""}${pad(Math.floor(s / 60) % 60)}:${pad(Math.floor(s) % 60)}`;
  return tenths ? `${base}.${Math.round((s % 1) * 10)}` : base;
}
const length = () => (Number.isFinite(v.duration) ? v.duration : 0);

/* ---------- frames ---------- */
const threshold = () => +$("threshold").value;
function frames() {
  const auto = samples.filter(
    (s, i) => (i === 0 || s.change > threshold()) && !removed.has(s.t),
  );
  return [...auto, ...manual]
    .sort((a, b) => a.t - b.t)
    .map((f, i) => ({
      ...f,
      label:
        labels.get(f.t) ??
        (manual.includes(f)
          ? "Captured frame"
          : (isSample && SAMPLE_LABELS[Math.floor(f.t / 4)]) ||
            "Scene " + (i + 1)),
    }));
}
const canvas = document.createElement("canvas");
const ctx = canvas.getContext("2d", { willReadFrequently: true });
function paint(video, width) {
  canvas.width = width;
  canvas.height =
    Math.round((width * video.videoHeight) / video.videoWidth) || 1;
  ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
}
function picture(video) {
  paint(video, 640);
  return canvas.toDataURL("image/jpeg", 0.84);
}

/* ---------- small feedback ---------- */
let timer;
function toast(message, undo) {
  const box = $("toast");
  box.textContent = message;
  if (undo) {
    const b = document.createElement("button");
    b.textContent = "Undo";
    b.onclick = () => {
      box.hidden = true;
      undo();
    };
    box.append(b);
  }
  box.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => (box.hidden = true), undo ? 7000 : 3000);
}

/* ---------- drawing ---------- */
function drawSheet() {
  const list = frames();
  $("count").textContent =
    list.length + (list.length === 1 ? " frame" : " frames");
  $("print").disabled =
    $("json").disabled =
    $("chapters").disabled =
      !list.length;
  $("restore").hidden = !removed.size;
  $("restore").textContent =
    `Bring back ${removed.size} removed ${removed.size === 1 ? "frame" : "frames"}`;
  $("scenes").innerHTML =
    list
      .map(
        (f, i) => `<li data-t="${f.t}">
        <button class="shot" data-jump="${f.t}" aria-label="Go to ${clock(f.t, true)}, ${esc(f.label)}"><img src="${f.src}" alt=""><svg class="loop" viewBox="0 0 160 90" preserveAspectRatio="none" aria-hidden="true"><path pathLength="1" d="M9 7C48 2 112 1 153 5c4 25 4 56 1 80-40 3-106 4-148 1C2 60 3 30 10 3"/></svg></button>
        <div class="cap"><span class="no">${i + 1}</span><span class="tc">${clock(f.t, true)}</span><button class="out" data-del="${f.t}" aria-label="Remove frame ${i + 1}">Remove</button></div>
        <input maxlength="70" aria-label="Label for frame ${i + 1}" data-label="${f.t}" value="${esc(f.label)}"></li>`,
      )
      .join("") ||
    `<li class="empty">${scanning ? "Looking for the first frame." : length() ? "No frames yet. Play the video and capture one." : "Frames will appear here."}</li>`;
  picked = "";
  follow();
  fly(list);
}
// A new frame leaves the video and lands in its place on the sheet.
function fly(list) {
  const fresh = list.filter((f) => !shown.has(f.t));
  shown = new Set(list.map((f) => f.t));
  // Many at once means the line moved. Then the frames just appear.
  if (!fresh.length || fresh.length > 3) return;
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const from = v.getBoundingClientRect();
  for (const f of fresh) {
    const img = document.querySelector(`[data-t="${f.t}"] img`);
    const to = img?.getBoundingClientRect();
    if (!to?.width || to.top > innerHeight || from.bottom < 0) continue;
    const dx = from.left + from.width / 2 - to.left - to.width / 2;
    const dy = from.top + from.height / 2 - to.top - to.height / 2;
    img.animate(
      [
        {
          transform: `translate(${dx}px, ${dy}px) scale(${from.width / to.width})`,
          opacity: 0,
        },
        { opacity: 1, offset: 0.25 },
        { transform: "none" },
      ],
      { duration: 620, easing: "cubic-bezier(0.22, 1, 0.36, 1)" },
    );
  }
}
function drawGraph() {
  const n = samples.length;
  const total = length();
  const top = Math.max(60, ...samples.map((s) => s.change)) * 1.08;
  const step = total ? spacing(total) / total : 0;
  $("bars").setAttribute("viewBox", "0 0 1000 100");
  $("bars").innerHTML = samples
    .slice(0, n)
    .map((s, i) => {
      const h = Math.max(1.5, (s.change / top) * 100);
      const w = Math.max(2, step * 1000 * 0.62);
      return `<rect x="${((s.t / total) * 1000).toFixed(2)}" y="${(100 - h).toFixed(2)}" width="${w.toFixed(2)}" height="${h.toFixed(2)}" class="${i && s.change > threshold() ? "cut" : ""}"/>`;
    })
    .join("");
  $("line").style.bottom = (threshold() / top) * 100 + "%";
  $("line").hidden = !n;
}
// Playhead, clock, and the pencil loop around the frame that is on screen.
function follow() {
  const total = length();
  const t = v.currentTime || 0;
  $("head").style.left = (total ? (t / total) * 100 : 0) + "%";
  $("now").textContent = clock(t, true);
  $("graph").setAttribute("aria-valuemax", total.toFixed(1));
  $("graph").setAttribute("aria-valuenow", t.toFixed(1));
  $("graph").setAttribute("aria-valuetext", clock(t, true));
  const items = [...document.querySelectorAll("#scenes [data-t]")];
  const on = items.filter((el) => +el.dataset.t <= t + 0.05).at(-1);
  const key = on?.dataset.t ?? "";
  if (key === picked && on?.classList.contains("on")) return;
  picked = key;
  items.forEach((el) => el.classList.toggle("on", el === on));
}

/* ---------- scanning ---------- */
const spacing = (total) => Math.max(0.5, total / 240);
function once(target, name, ms = 6000) {
  return new Promise((ok, fail) => {
    const end = (done) => () => {
      clearTimeout(limit);
      target.removeEventListener(name, good);
      target.removeEventListener("error", bad);
      done();
    };
    const good = end(ok);
    const bad = end(() => fail(Error("video")));
    const limit = setTimeout(
      end(() => fail(Error("slow"))),
      ms,
    );
    target.addEventListener(name, good);
    target.addEventListener("error", bad);
  });
}
async function seek(video, t) {
  if (Math.abs(video.currentTime - t) < 0.002 && video.readyState >= 2) return;
  const wait = once(video, "seeked");
  video.currentTime = t;
  await wait;
}
function busy(on) {
  scanning = on;
  $("progress").hidden = !on;
  $("analyze").hidden = !on && samples.length > 0 && !stopped;
  $("analyze").textContent = on ? "Stop scan" : "Scan again";
}
let stopped = false;
async function scan() {
  const mine = ++run;
  const total = length();
  samples = [];
  stopped = false;
  busy(true);
  $("progress").value = 0;
  $("hint").textContent = "Comparing frames on this device.";
  drawSheet();
  drawGraph();
  try {
    if (probe.src !== v.src) {
      const wait = once(probe, "loadeddata", 15000);
      probe.src = v.src;
      await wait;
    }
    if (mine !== run) return;
    const step = spacing(total);
    let before = null;
    for (let k = 0; k * step < total - 0.02; k++) {
      const t = +(k * step).toFixed(2);
      await seek(probe, t);
      if (mine !== run) return;
      paint(probe, 48);
      const now = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
      let sum = 0;
      if (before)
        for (let i = 0; i < now.length; i += 4)
          sum +=
            Math.abs(now[i] - before[i]) +
            Math.abs(now[i + 1] - before[i + 1]) +
            Math.abs(now[i + 2] - before[i + 2]);
      const change = before ? (sum / (now.length * 0.75 * 255)) * 100 : 0;
      before = now;
      samples.push({ t, change, src: picture(probe) });
      $("progress").value = (t / total) * 100;
      if (!k || change > threshold()) refresh();
      drawGraph();
    }
    $("hint").textContent =
      `Compared a frame every ${+step.toFixed(2)} seconds. Very short shots can fall in between, so capture those by hand.`;
  } catch {
    if (mine !== run) return;
    stopped = true;
    $("hint").textContent =
      "The scan could not finish. Scan again, or capture the frames you need by hand.";
  }
  busy(false);
  refresh();
  drawGraph();
}
// Redraw the frames without taking the keyboard away from a label.
function refresh() {
  const el = document.activeElement;
  const key = ["label", "jump", "del"].find((k) => k in (el?.dataset || {}));
  const t = key && el.dataset[key];
  const caret = key === "label" ? el.selectionStart : null;
  drawSheet();
  if (!key) return;
  const next = document.querySelector(`[data-${key}="${t}"]`);
  next?.focus();
  if (caret !== null) next?.setSelectionRange(caret, caret);
}
$("analyze").onclick = () => {
  if (!scanning) return scan();
  run++;
  stopped = true;
  busy(false);
  refresh();
  $("hint").textContent = `Scan stopped at ${clock(samples.at(-1)?.t || 0)}.`;
};

/* ---------- opening a clip ---------- */
function openClip(address, name) {
  run++;
  if (url && url !== sampleURL) URL.revokeObjectURL(url);
  url = address;
  isSample = address === sampleURL;
  samples = [];
  manual = [];
  shown = new Set();
  labels = new Map();
  removed = new Set();
  $("example").hidden = isSample || !sampleURL;
  $("name").textContent = name;
  $("info").textContent = "";
  $("mark").disabled = $("play").disabled = true;
  $("analyze").hidden = $("progress").hidden = true;
  $("hint").textContent = "Opening the video.";
  v.src = address;
  drawSheet();
  drawGraph();
}
v.addEventListener("loadeddata", async () => {
  const mine = run;
  // Some screen recordings do not say how long they are until you reach the end.
  if (v.duration === Infinity) {
    try {
      const wait = once(v, "seeked");
      v.currentTime = 1e7;
      await wait;
      await seek(v, 0);
    } catch {}
    if (mine !== run) return;
  }
  if (!length() || !v.videoWidth) {
    $("hint").textContent =
      "This file has no picture that VisionForge can read. Try another video.";
    return;
  }
  $("info").innerHTML =
    `of ${clock(v.duration)}<i>, ${v.videoWidth} × ${v.videoHeight}</i>`;
  $("mark").disabled = $("play").disabled = false;
  scan();
});
v.addEventListener("error", () => {
  run++;
  scanning = false;
  $("progress").hidden = $("analyze").hidden = true;
  drawSheet();
  $("hint").textContent =
    "Your browser cannot play this video. MP4 (H.264) and WebM usually work.";
});
function openFile(file) {
  if (!file) return;
  if (file.type && !file.type.startsWith("video/"))
    return toast("Choose a video file");
  openClip(URL.createObjectURL(file), file.name);
}
$("load").onclick = () => $("file").click();
$("file").onchange = (e) => {
  openFile(e.target.files[0]);
  e.target.value = "";
};
$("example").onclick = () => openClip(sampleURL, "Design notes");
for (const name of ["dragover", "dragleave", "drop"])
  document.addEventListener(name, (e) => {
    e.preventDefault();
    $("drop").classList.toggle("over", name === "dragover");
    if (name === "drop") openFile(e.dataTransfer?.files[0]);
  });

/* ---------- player ---------- */
const toggle = () => {
  if ($("play").disabled) return;
  if (v.paused) v.play()?.catch(() => {});
  else v.pause();
};
const jump = (t) => {
  v.pause();
  v.currentTime = Math.min(Math.max(0, t), Math.max(0, length() - 0.01));
  follow();
};
$("play").onclick = v.onclick = toggle;
v.onplay = v.onpause = () => {
  $("play").setAttribute("aria-label", v.paused ? "Play" : "Pause");
  $("playicon").setAttribute(
    "d",
    v.paused ? "M6 4l10 6-10 6z" : "M5 4h4v12H5zM11 4h4v12h-4z",
  );
  const tick = () => {
    follow();
    if (!v.paused) requestAnimationFrame(tick);
  };
  tick();
};
v.addEventListener("seeked", follow);
$("sound").onclick = () => {
  v.muted = !v.muted;
  $("sound").textContent = v.muted ? "Sound off" : "Sound on";
  $("sound").setAttribute("aria-pressed", !v.muted);
};

// Two soft clicks when you capture by hand, only while the sound is on.
let audio;
function shutter() {
  if (v.muted) return;
  try {
    audio ??= new AudioContext();
    audio.resume();
    for (const at of [0, 0.07]) {
      const t = audio.currentTime + at;
      const o = audio.createOscillator();
      const g = audio.createGain();
      o.type = "square";
      o.frequency.setValueAtTime(at ? 900 : 1500, t);
      o.frequency.exponentialRampToValueAtTime(200, t + 0.03);
      g.gain.setValueAtTime(0.06, t);
      g.gain.exponentialRampToValueAtTime(0.0001, t + 0.04);
      o.connect(g).connect(audio.destination);
      o.start(t);
      o.stop(t + 0.05);
    }
  } catch {}
}

const atX = (e) => {
  const box = $("graph").getBoundingClientRect();
  return (
    Math.min(1, Math.max(0, (e.clientX - box.left) / box.width)) * length()
  );
};
$("graph").onpointerdown = (e) => {
  if (!length()) return;
  $("graph").setPointerCapture?.(e.pointerId);
  jump(atX(e));
};
$("graph").onpointermove = (e) => {
  if (!length()) return;
  const t = atX(e);
  if (e.buttons) jump(t);
  const near = samples.reduce(
    (best, s) => (s.t <= t + 0.001 ? s : best),
    samples[0],
  );
  $("tip").hidden = !near;
  if (!near) return;
  $("tip").textContent =
    `${clock(near.t, true)}, ${Math.round(near.change)}% change`;
  $("tip").style.left = (t / length()) * 100 + "%";
};
$("graph").onpointerleave = () => ($("tip").hidden = true);
$("graph").onkeydown = (e) => {
  const step = {
    ArrowRight: 0.1,
    ArrowLeft: -0.1,
    PageUp: 1,
    PageDown: -1,
  }[e.key];
  if (e.key === " ") toggle();
  else if (e.key === "Home") jump(0);
  else if (e.key === "End") jump(length());
  else if (step) jump(v.currentTime + step);
  else return;
  e.preventDefault();
};

/* ---------- editing the storyboard ---------- */
$("threshold").oninput = () => {
  $("val").textContent = threshold() + "%";
  drawSheet();
  drawGraph();
};
$("mark").onclick = () => {
  if (v.readyState < 2) return;
  v.pause();
  const t = +v.currentTime.toFixed(2);
  if (frames().some((f) => Math.abs(f.t - t) < 0.05))
    return toast("This frame is already in the storyboard");
  manual.push({ t, src: picture(v) });
  shutter();
  drawSheet();
  const input = document.querySelector(`[data-label="${t}"]`);
  input?.focus();
  input?.select();
};
$("scenes").addEventListener("input", (e) => {
  if (e.target.dataset.label)
    labels.set(+e.target.dataset.label, e.target.value);
});
$("scenes").addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.jump) jump(+b.dataset.jump);
  if (b.dataset.del) {
    const t = +b.dataset.del;
    const keep = [manual, new Set(removed)];
    if (manual.some((f) => f.t === t)) manual = manual.filter((f) => f.t !== t);
    else removed.add(t);
    drawSheet();
    $("sheet").focus({ preventScroll: true });
    toast("Frame removed", () => {
      [manual, removed] = keep;
      drawSheet();
    });
  }
});
$("restore").onclick = () => {
  removed = new Set();
  drawSheet();
};
$("json").onclick = () => {
  const list = frames().map((f) => ({ seconds: f.t, label: f.label }));
  const address = URL.createObjectURL(
    new Blob([JSON.stringify(list, null, 2)], { type: "application/json" }),
  );
  const a = document.createElement("a");
  a.href = address;
  a.download = "storyboard.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(address), 5000);
  toast(`${list.length} ${list.length === 1 ? "frame" : "frames"} saved`);
};
$("print").onclick = () => window.print();
// One line per frame, the way a video description lists its chapters.
$("chapters").onclick = async () => {
  const list = frames();
  const text = list.map((f) => `${clock(f.t)} ${f.label.trim()}`).join("\n");
  try {
    await navigator.clipboard.writeText(text);
    toast(
      `${list.length} ${list.length === 1 ? "chapter" : "chapters"} copied, ready for a video description`,
    );
  } catch {
    let box = $("byhand");
    if (!box) {
      box = document.createElement("textarea");
      box.id = "byhand";
      box.readOnly = true;
      box.setAttribute("aria-label", "Chapters to copy");
      $("scenes").before(box);
    }
    box.rows = Math.min(10, list.length);
    box.value = text;
    box.focus();
    box.select();
    toast("Selected. Press Ctrl+C to copy.");
  }
};

/* ---------- start ---------- */
$("mark").disabled = $("play").disabled = true;
$("analyze").hidden = $("progress").hidden = true;
$("hint").textContent = "Loading the sample video.";
drawSheet();
drawGraph();
fetch("design.webm")
  .then((r) => {
    if (!r.ok) throw Error();
    return r.blob();
  })
  .then((file) => {
    sampleURL = URL.createObjectURL(file);
    // Keep a video that was opened while the sample was still loading.
    if (!url) openClip(sampleURL, "Design notes");
    else $("example").hidden = false;
  })
  .catch(() => {
    if (!url)
      $("hint").textContent =
        "The sample could not load. Open a video of your own.";
  });
