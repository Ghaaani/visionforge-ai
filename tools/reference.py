# -*- coding: utf-8 -*-
"""EPG Video Analyzer — batch visual detection and review reports.
Python 3.10+, OpenCV, Pillow; FFmpeg and ffprobe must be on PATH.
"""

from __future__ import annotations
import argparse, csv, json, math, re, shutil, subprocess, sys
from pathlib import Path
import cv2
import numpy as np

VIDEOS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v"}
ROOT = Path.cwd()


def run(cmd):
    return subprocess.run(
        cmd, check=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )


def ffprobe_duration(path):
    try:
        result = run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ]
        )
        return float(result.stdout.strip())
    except Exception:
        return 0.0


def timecode(t):
    t = max(0, float(t))
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h:02}:{m:02}:{s:06.3f}"


def score_names(videos, folder):
    """One CSV name per video, even when two folders hold the same file name."""
    names, used = [], set()
    for video in videos:
        relative = video.relative_to(folder).as_posix()
        base = re.sub(r"[^\w.-]", "_", relative)[-100:]
        name, n = base, 2
        while name.lower() in used:
            name, n = f"{base}_{n}", n + 1
        used.add(name.lower())
        names.append(name + ".csv")
    return names


def read_gray(path):
    # cv2.imread cannot open accented or Arabic paths on Windows.
    if not path.is_file():
        raise FileNotFoundError(f"Image introuvable : {path}")
    data = np.frombuffer(path.read_bytes(), np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_GRAYSCALE) if data.size else None
    if img is None:
        raise ValueError(f"Image illisible : {path}")
    return img


def write_image(path, img):
    ok, data = cv2.imencode(path.suffix, img)
    if not ok:
        raise RuntimeError(f"Impossible d'enregistrer l'image : {path}")
    path.write_bytes(data.tobytes())


def extract_frame(video, seconds):
    cap = cv2.VideoCapture(str(video))
    cap.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000)
    ok, img = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError("Impossible de lire cette image vidéo.")
    return img


def reference_from_video(video, seconds, output):
    frame = extract_frame(video, seconds)
    roi = cv2.selectROI(
        "EPG - Choisissez la zone source (ENTER pour valider)", frame, False, False
    )
    cv2.destroyAllWindows()
    x, y, w, h = map(int, roi)
    if w < 20 or h < 10:
        raise ValueError("Selection annulee ou trop petite.")
    write_image(output, frame[y : y + h, x : x + w])
    meta = {
        "reference_width": frame.shape[1],
        "reference_height": frame.shape[0],
        "x": x,
        "y": y,
        "w": w,
        "h": h,
        "video": str(video),
        "time": seconds,
    }
    output.with_suffix(".json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print(f"Template créé : {output} ; coordonnées : {meta}")


def load_reference(template):
    img = read_gray(template)
    config = template.with_suffix(".json")
    meta = json.loads(config.read_text(encoding="utf8")) if config.exists() else {}
    return img, meta


def confidence(frame, reference, meta):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    W, H = gray.shape[1], gray.shape[0]
    if meta.get("reference_width"):
        sx = W / meta["reference_width"]
        sy = H / meta["reference_height"]
        x = int(meta["x"] * sx)
        y = int(meta["y"] * sy)
        tw = max(12, round(meta["w"] * sx))
        th = max(10, round(meta["h"] * sy))
        padx = max(16, int(tw * 0.17))
        pady = max(12, int(th * 0.6))
        search = gray[
            max(0, y - pady) : min(H, y + th + pady),
            max(0, x - padx) : min(W, x + tw + padx),
        ]
        ref = cv2.resize(reference, (tw, th), interpolation=cv2.INTER_AREA)
    else:
        # Mode image reference only: explore entire video, limited to downsized 640px
        scale = min(1.0, 640 / W)
        search = cv2.resize(gray, None, fx=scale, fy=scale) if scale < 1 else gray
        ref = reference
        # Template image pixels do not automatically have the same scale as the video.
        # Prefer a visual reference selected from a video using --make-template.
        targetW = int(min(search.shape[1] * 0.68, ref.shape[1]))
        targetH = int(ref.shape[0] * targetW / ref.shape[1])
        ref = cv2.resize(ref, (max(10, targetW), max(10, targetH)))
    if min(search.shape[:2]) < 8:
        return 0.0
    scores = []
    for s in (0.95, 1.0, 1.05):
        rw = max(8, int(ref.shape[1] * s))
        rh = max(8, int(ref.shape[0] * s))
        if rw > search.shape[1] or rh > search.shape[0]:
            continue
        item = cv2.resize(ref, (rw, rh))
        if item.std() < 8:
            continue
        res = cv2.matchTemplate(search, item, cv2.TM_CCOEFF_NORMED)
        scores.append(float(np.max(res)))
    return max(scores, default=0.0)


def detect(video, reference, meta, step, threshold, margin=0.4, min_duration=1.0):
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError("Impossible de lire la vidéo")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    dur = ffprobe_duration(video) or (cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps)
    timestamps = np.arange(0, dur, max(0.25, step))
    observations = []
    for i, t in enumerate(timestamps):
        cap.set(cv2.CAP_PROP_POS_MSEC, float(t) * 1000)
        ok, frame = cap.read()
        if not ok:
            continue
        score = confidence(frame, reference, meta)
        observations.append((float(t), score))
        if i % 120 == 0:
            print(f"    {timecode(t)} / {timecode(dur)}  score={score:.3f}", flush=True)
    cap.release()
    # Bridge isolated classification gaps of max 1 sample, then build timed intervals.
    flags = [score >= threshold for _, score in observations]
    for i in range(1, len(flags) - 1):
        if not flags[i] and flags[i - 1] and flags[i + 1]:
            flags[i] = True
    intervals = []
    start = None
    values = []
    for i, (t, score) in enumerate(observations):
        hit = flags[i]
        if hit and start is None:
            start = max(0, t - margin)
            values = []
        if hit:
            values.append(score)
        if start is not None and (not hit or i == len(observations) - 1):
            end = min(dur, (t if not hit else t + step) + margin)
            if end - start >= min_duration:
                intervals.append([start, end, round(float(np.mean(values)), 3)])
            start = None
    merged = []
    for st, en, sc in intervals:
        if merged and st - merged[-1][1] < 1.0:
            merged[-1][1] = en
            merged[-1][2] = max(sc, merged[-1][2])
        else:
            merged.append([st, en, sc])
    return dur, merged, observations


def export_reports(rows, output):
    output.mkdir(parents=True, exist_ok=True)
    headers = [
        "video",
        "debut_secondes",
        "fin_secondes",
        "debut",
        "fin",
        "duree_secondes",
        "confiance",
        "statut",
    ]
    with (output / "detections.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=headers, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    (output / "detections.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf8"
    )


def main():
    p = argparse.ArgumentParser(
        description="Analyse des séquences par image de référence"
    )
    p.add_argument("--input", help="Dossier contenant les vidéos téléchargées")
    p.add_argument("--output", default="RESULTATS_EPG")
    p.add_argument(
        "--template", help="Image de référence capturée avec --make-template"
    )
    p.add_argument(
        "--make-template", help="Vidéo à partir de laquelle extraire une référence"
    )
    p.add_argument(
        "--at",
        type=float,
        default=90.0,
        help="Instant (secondes) de référence visuelle",
    )
    p.add_argument(
        "--step", type=float, default=1.0, help="Échantillonnage, en secondes"
    )
    p.add_argument(
        "--threshold", type=float, default=0.76, help="Seuil de similarité (0-1)"
    )
    args = p.parse_args()
    if args.step <= 0 or not 0 < args.threshold <= 1:
        p.error("Invalid step or threshold")
    if args.make_template:
        reference_from_video(
            Path(args.make_template), args.at, ROOT / "reference_source.png"
        )
        return
    if not args.input or not args.template:
        p.error("--input et --template sont obligatoires")
    folder = Path(args.input)
    dest = Path(args.output)
    dest.mkdir(parents=True, exist_ok=True)
    videos = sorted(
        p
        for p in folder.rglob("*")
        if p.is_file()
        and p.suffix.lower() in VIDEOS
        and not p.resolve().is_relative_to(dest.resolve())
    )
    if not videos:
        p.error("Aucune vidéo dans le dossier fourni")
    reference, meta = load_reference(Path(args.template))
    rows = []
    summary = []
    names = score_names(videos, folder)
    for index, video in enumerate(videos, 1):
        label = video.relative_to(folder).as_posix()
        print(f"[{index}/{len(videos)}] {label}", flush=True)
        try:
            duration, intervals, observations = detect(
                video, reference, meta, args.step, args.threshold
            )
            report_folder = dest / "scores"
            report_folder.mkdir(exist_ok=True)
            with (report_folder / names[index - 1]).open(
                "w", newline="", encoding="utf-8-sig"
            ) as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["secondes", "similarité"])
                w.writerows(observations)
            for s, e, score in intervals:
                rows.append(
                    dict(
                        video=label,
                        debut_secondes=round(s, 2),
                        fin_secondes=round(e, 2),
                        debut=timecode(s),
                        fin=timecode(e),
                        duree_secondes=round(e - s, 2),
                        confiance=score,
                        statut="À VÉRIFIER",
                    )
                )
            summary.append(
                {
                    "video": label,
                    "duration": duration,
                    "detections": len(intervals),
                    "intervals": intervals,
                }
            )
        except Exception as exc:
            print("   ERREUR :", exc, flush=True)
            summary.append({"video": label, "error": str(exc)})
        export_reports(rows, dest)
        (dest / "resume.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf8"
        )
    print(
        f"\nTERMINE : {dest.resolve()} - {len(videos)} vidéos, {len(rows)} zones détectées.",
        flush=True,
    )
    print(
        "Important : contrôler les détections et préserver les crédits du contenu original."
    )


if __name__ == "__main__":
    main()
