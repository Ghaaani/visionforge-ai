# VisionForge

[**Open live demo**](https://ghaaani.github.io/visionforge-ai/) · [Français](README.fr.md) · [Code](docs/app.js) · [Test](tests/smoke.py)

Turn a recording into a printable, timestamped storyboard. Review the suggested cuts, label the frames that matter and export a shot list. The browser processes local media on your device.

![VisionForge — desktop preview](docs/preview.webp)

## Built with

- **Languages:** HTML, CSS and JavaScript for the web app, Python for the optional tools
- **In the browser:** ES modules, HTML video, Canvas, Web Animations, Web Audio, Clipboard and print styles
- **Python tools:** OpenCV, NumPy, ReportLab and FFmpeg
- **Testing and hosting:** Playwright and GitHub Pages
- **Skills shown:** video processing, classical computer vision, data drawing, print design

## Try it in a minute

1. Let the bundled 16-second design lesson load. Each frame it keeps flies from the video to the storyboard. Select **Balance** to seek to 4 seconds.
2. Rename the shot, remove another and use **Capture this frame** to add a replacement. Removed frames can be brought back.
3. Use **Save JSON** for editing or **Print or PDF** for a visual handout. **Copy chapters** gives the times and labels as text for a video description. Export before opening another video.
4. Choose **Open video** or drop a file on the page to try a local recording. The graph shows how much the picture changes over time. Lower the threshold line to keep subtler changes. Your labels stay.

## How it works

The browser seeks through a video and compares the mean absolute RGB difference between consecutive downscaled samples. The interval is the greater of 0.5 seconds and the duration divided by 240. The storyboard combines timed thumbnails with editable labels. A JSON entry looks like `{"seconds":4,"label":"Balance"}`.

### Optional Python tools

Use Python 3.10+ in a virtual environment. The PDF utility selects stable frames with OpenCV and builds a ReportLab document. It can scan a folder with `--recursif --uniques`.

```sh
python -m pip install -r requirements.txt
python tools/videos_vers_pdf.py docs/design.webm --sortie results
```

For template matching, install FFmpeg with ffprobe on PATH. On a desktop, choose a rectangle in your own clip and confirm with Enter. The second command scans the clips directory and writes review reports.

```sh
python tools/reference.py --make-template clip.mp4 --at 4
python tools/reference.py --input clips --template reference_source.png --output review
```

## Run locally

Clone the repository and serve the static files with Python 3. No build step or API key is required for the web app.

```sh
git clone https://github.com/Ghaaani/visionforge-ai.git
cd visionforge-ai
python -m http.server 8080 --bind 127.0.0.1 --directory docs
```

Open [localhost:8080](http://127.0.0.1:8080/). GitHub Pages serves `main` → `/docs`.

## Verification

The included sample should yield 0, 4, 8 and 12 seconds at the default threshold. The browser test edits, exports, removes, captures and rescans. The Python sample should yield a four-page PDF.

In a second terminal at the repository root, run the browser test against the local site.

```sh
python -m pip install playwright
python -m playwright install chromium
python tests/smoke.py
```

## Scope and limitations

The detector uses classical computer vision. It has no trained model, transcription or automatic redaction. Fast cuts can fall between samples. Camera motion can cause extra frames. Opening another video replaces the storyboard. Browser codec support varies. The optional desktop region picker requires a graphical environment and was not tested here.

## Design reference

[Descript](https://www.descript.com/video-editing) — a reference for moving between a navigable outline and the source recording. VisionForge uses still frames as the outline.
