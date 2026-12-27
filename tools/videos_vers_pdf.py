# -*- coding: utf-8 -*-
"""Extraire les changements d'ecran d'une liste de videos en PDF.

Exemples :
  py videos_vers_pdf.py "C:\\Users\\EPG PC\\Desktop\\videos"
  py videos_vers_pdf.py "C:\\Users\\EPG PC\\Desktop\\videos" --intervalle 0.5 --sensibilite 0.012

Une capture est conservee uniquement lorsque la nouvelle image reste stable
sur plusieurs echantillons. Le contenu capture reste la frame originale.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

try:
    import cv2
    import numpy as np
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.pdfgen import canvas
except ImportError as exc:
    print("DEPENDANCES MANQUANTES. Lancez : py -m pip install -r requirements.txt")
    print("Detail :", exc)
    sys.exit(1)

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".wmv"}


def natural_key(path: Path):
    return [
        int(piece) if piece.isdigit() else piece.lower()
        for piece in re.split(r"(\d+)", str(path))
    ]


def safe_name(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1F]', "_", name).strip(" .")
    return name[:150] or "video"


def output_names(videos: list[Path], folder: Path) -> list[str]:
    """Keep the video name, and add its folder when two videos share one."""
    stems = [safe_name(v.stem).lower() for v in videos]
    names, used = [], set()
    for video, stem in zip(videos, stems):
        base = safe_name(video.stem)
        if stems.count(stem) > 1:
            parts = video.relative_to(folder).parts
            # The extension tells lesson.mp4 from lesson.mkv in one folder.
            base = safe_name(" - ".join(parts)[-150:])
        name, n = base, 2
        while name.lower() in used:
            name, n = f"{base} ({n})", n + 1
        used.add(name.lower())
        names.append(name)
    return names


def ascii_pdf(text: str) -> str:
    return (
        unicodedata.normalize("NFKD", text).encode("ascii", "replace").decode("ascii")
    )


def timestamp(seconds: float) -> str:
    s = max(0, round(seconds))
    h, rest = divmod(s, 3600)
    m, s = divmod(rest, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def signature(frame: np.ndarray, ignore_bottom: float, ignore_right: float):
    h, w = frame.shape[:2]
    region = frame[
        : max(1, round(h * (1 - ignore_bottom))),
        : max(1, round(w * (1 - ignore_right))),
    ]
    # Comparaison sur une miniature pour etre moins sensible aux vibrations,
    # au bruit de compression et aux mouvements du curseur.
    target_w = 400
    target_h = max(24, round(region.shape[0] * target_w / max(1, region.shape[1])))
    small = cv2.resize(region, (target_w, target_h), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    edges = cv2.Canny(gray, 70, 150)
    return gray, edges


def change_score(sig_a, sig_b) -> float:
    gray_a, edge_a = sig_a
    gray_b, edge_b = sig_b
    pixel_fraction = np.mean(cv2.absdiff(gray_a, gray_b) > 22)
    edge_fraction = np.mean(cv2.bitwise_xor(edge_a, edge_b) > 0)
    return float(max(pixel_fraction, 0.70 * edge_fraction))


def blank_frame(sig) -> bool:
    gray = sig[0]
    return bool(gray.std() < 6 and (gray.mean() < 14 or gray.mean() > 248))


def jpeg_capture(
    frame: np.ndarray, out_path: Path, quality: int, max_width: int
) -> None:
    h, w = frame.shape[:2]
    if max_width > 0 and w > max_width:
        frame = cv2.resize(
            frame, (max_width, round(h * max_width / w)), interpolation=cv2.INTER_AREA
        )
    params = [cv2.IMWRITE_JPEG_QUALITY, quality]
    # cv2.imencode + bytes preserves paths containing Arabic, accents, etc. on Windows.
    encoded_ok, jpeg_buffer = cv2.imencode(".jpg", frame, params)
    if not encoded_ok:
        raise OSError(f"Impossible de sauvegarder l'image : {out_path}")
    out_path.write_bytes(jpeg_buffer.tobytes())


def pdf_from_images(
    video_stem: str, images: list[tuple[Path, float]], pdf_path: Path
) -> None:
    """Conserver une image par page, page paysage et horodatage lisible."""
    from reportlab.lib.utils import ImageReader

    page_w, page_h = landscape(A4)
    pdf = canvas.Canvas(str(pdf_path), pagesize=(page_w, page_h), pageCompression=1)
    pdf.setTitle(video_stem)
    pdf.setAuthor("Extraction automatique des changements d'ecran")
    margin_x, margin_top, margin_bottom = 22, 21, 24
    header_h = 18
    available_w = page_w - margin_x * 2
    available_h = page_h - margin_top - margin_bottom - header_h

    title = ascii_pdf(video_stem)
    if len(title) > 86:
        title = title[:83] + "..."

    for i, (file_path, at_s) in enumerate(images, start=1):
        img = ImageReader(str(file_path))
        src_w, src_h = img.getSize()
        scale = min(available_w / src_w, available_h / src_h)
        draw_w, draw_h = src_w * scale, src_h * scale
        x = (page_w - draw_w) / 2
        y = margin_bottom + (available_h - draw_h) / 2
        pdf.drawImage(
            str(file_path),
            x,
            y,
            width=draw_w,
            height=draw_h,
            preserveAspectRatio=True,
            mask="auto",
        )
        pdf.setFont("Helvetica", 8.5)
        pdf.setFillColor(colors.HexColor("#333333"))
        pdf.drawString(margin_x, page_h - 22, title)
        pdf.drawRightString(
            page_w - margin_x,
            page_h - 22,
            f"Image {i:03d}/{len(images):03d} | {timestamp(at_s)}",
        )
        pdf.setStrokeColor(colors.HexColor("#E3E3E3"))
        pdf.line(
            margin_x,
            page_h - margin_top - header_h,
            page_w - margin_x,
            page_h - margin_top - header_h,
        )
        pdf.showPage()
    pdf.save()


def process_video(
    video_path: Path, output_dir: Path, args, name: str
) -> tuple[int, Path | None]:
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        print(f"  [ERREUR] Fichier video illisible : {video_path.name}")
        return 0, None
    fps = capture.get(cv2.CAP_PROP_FPS)
    frame_count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
    if fps <= 0 or frame_count <= 0:
        print(f"  [ERREUR] Duree de video indisponible : {video_path.name}")
        capture.release()
        return 0, None
    duration = frame_count / fps
    start = min(args.debut, duration)
    end = max(start, duration - args.fin)
    if end - start < 0.05:
        print(f"  [ERREUR] Intervalle de video vide : {video_path.name}")
        capture.release()
        return 0, None

    output_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = output_dir / f"{name}.pdf"

    # Un dossier temporaire est supprime automatiquement, sauf si on demande
    # explicitement la conservation des JPEG avec --garder-images.
    with tempfile.TemporaryDirectory(prefix="screens_video_") as tmp:
        images_dir = (
            output_dir / "Images" / name
            if args.garder_images
            else Path(tmp)
        )
        images_dir.mkdir(parents=True, exist_ok=True)
        images: list[tuple[Path, float]] = []
        accepted_sig = None
        candidate_sig = None
        candidate_hits = 0
        first_frame = None
        all_signatures = []
        t = start
        n_samples = 0
        next_progress = 20

        while t < end:
            capture.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            ok, frame = capture.read()
            if not ok:
                # Certains codecs ne permettent pas de chercher tres pres de la fin.
                t += args.intervalle
                continue
            n_samples += 1
            if first_frame is None:
                first_frame = frame.copy()
            sig = signature(frame, args.ignorer_bas, args.ignorer_droite)

            if not blank_frame(sig):
                distance = (
                    change_score(accepted_sig, sig) if accepted_sig is not None else 1.0
                )
                if accepted_sig is not None and distance < args.sensibilite:
                    candidate_sig, candidate_hits = None, 0
                else:
                    if (
                        candidate_sig is not None
                        and change_score(candidate_sig, sig) <= args.stabilite
                    ):
                        candidate_hits += 1
                    else:
                        candidate_sig, candidate_hits = sig, 1

                    if candidate_hits >= args.stables:
                        repeated = args.uniques and any(
                            change_score(old, sig) < args.sensibilite
                            for old in all_signatures
                        )
                        # Meme si la page revient plus tard, actualiser la page de
                        # reference afin de ne pas declencher une fausse 'nouveaute'.
                        accepted_sig = sig
                        if not repeated:
                            filename = images_dir / f"{len(images) + 1:04d}.jpg"
                            jpeg_capture(
                                frame, filename, args.qualite, args.largeur_max
                            )
                            images.append((filename, t))
                            if args.uniques:
                                all_signatures.append(sig)
                        candidate_sig, candidate_hits = None, 0
            else:
                candidate_sig, candidate_hits = None, 0

            progress = int((t - start) / max(0.1, end - start) * 100)
            if progress >= next_progress:
                print(f"  ... {min(100, progress)} % | {len(images)} images capturees")
                next_progress += 20
            t += args.intervalle

        capture.release()
        if not images:
            if first_frame is None:
                print("  [ERREUR] Aucune image lisible dans cette video.")
                return 0, None
            print(
                "  [INFO] Aucune scene stable detectee : sauvegarde de la premiere image."
            )
            filename = images_dir / "0001.jpg"
            jpeg_capture(first_frame, filename, args.qualite, args.largeur_max)
            images.append((filename, start))

        pdf_from_images(video_path.stem, images, pdf_path)
        print(f"  [OK] {len(images)} pages : {pdf_path.name}")
        return len(images), pdf_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Capturer automatiquement chaque changement stable d'ecran et generer un PDF par video."
    )
    parser.add_argument(
        "source",
        nargs="?",
        default=str(Path(__file__).resolve().parent),
        help="Fichier vidéo ou dossier local.",
    )
    parser.add_argument(
        "--sortie", type=Path, help="Dossier des PDF (par defaut : PDF_Screenshots)."
    )
    parser.add_argument(
        "--intervalle",
        type=float,
        default=1.0,
        help="Secondes entre 2 controles de l'image (defaut : 1).",
    )
    parser.add_argument(
        "--sensibilite",
        type=float,
        default=0.018,
        help="Seuil de changement ; plus petit = plus de captures (defaut : 0.018).",
    )
    parser.add_argument(
        "--stabilite",
        type=float,
        default=0.010,
        help="Seuil de stabilite d'une nouvelle scene (defaut : 0.010).",
    )
    parser.add_argument(
        "--stables",
        type=int,
        default=2,
        help="Nombre de controles stables pour valider une capture (defaut : 2).",
    )
    parser.add_argument(
        "--ignorer-bas",
        type=float,
        default=0.12,
        help="Proportion du bas ignoree dans la detection (sous-titres ; defaut : 0.12).",
    )
    parser.add_argument(
        "--ignorer-droite",
        type=float,
        default=0.0,
        help="Proportion de droite ignoree dans la detection (defaut : 0).",
    )
    parser.add_argument(
        "--qualite", type=int, default=85, help="Qualite JPEG entre 1 et 100."
    )
    parser.add_argument(
        "--largeur-max",
        type=int,
        default=1920,
        help="Largeur maximum des captures ; 0 = resolution video originale.",
    )
    parser.add_argument(
        "--debut", type=float, default=0.0, help="Secondes a ignorer au debut."
    )
    parser.add_argument(
        "--fin", type=float, default=0.0, help="Secondes a ignorer a la fin."
    )
    parser.add_argument(
        "--garder-images", action="store_true", help="Conserver aussi les JPEG."
    )
    parser.add_argument(
        "--uniques",
        action="store_true",
        help="Eviter les ecrans deja vus dans une meme video.",
    )
    parser.add_argument(
        "--recursif", action="store_true", help="Inclure les sous-dossiers."
    )
    args = parser.parse_args()

    if (
        args.intervalle <= 0
        or args.sensibilite <= 0
        or args.stabilite <= 0
        or args.stables < 2
    ):
        parser.error(
            "Intervalle, sensibilite et stabilite doivent etre positifs ; stables >= 2."
        )
    if not (0 <= args.ignorer_bas < 0.7 and 0 <= args.ignorer_droite < 0.7):
        parser.error("Les proportions ignorees doivent etre entre 0 et 0.7.")
    if not 1 <= args.qualite <= 100 or args.largeur_max < 0:
        parser.error("Qualite entre 1 et 100 et largeur maximale >= 0.")
    if args.debut < 0 or args.fin < 0:
        parser.error("Les coupes de debut et fin doivent etre >= 0.")

    source = args.source.strip('"')
    source_path = Path(source).expanduser().resolve()
    if not source_path.exists():
        print("Chemin local introuvable", source_path)
        return 1

    folder = source_path.parent if source_path.is_file() else source_path
    output_dir = args.sortie.resolve() if args.sortie else folder / "PDF_Screenshots"
    if source_path.is_file():
        videos = [source_path] if source_path.suffix.lower() in VIDEO_EXTENSIONS else []
    else:
        iterator = source_path.rglob("*") if args.recursif else source_path.iterdir()
        videos = [
            p
            for p in iterator
            if p.is_file()
            and p.suffix.lower() in VIDEO_EXTENSIONS
            and output_dir not in p.parents
        ]
        videos.sort(key=natural_key)

    if not videos:
        print("ERREUR : aucune video .mp4/.mkv/.webm/.mov/.avi dans :", source_path)
        return 1

    print(f"\n{len(videos)} video(s) detectee(s).\nPDF de sortie : {output_dir}\n")
    success, failed, total_pages = 0, 0, 0
    names = output_names(videos, folder)
    for index, video in enumerate(videos, 1):
        print(f"[{index}/{len(videos)}] {video.relative_to(folder)}")
        try:
            num_pages, pdf_path = process_video(video, output_dir, args, names[index - 1])
            if pdf_path:
                success += 1
                total_pages += num_pages
            else:
                failed += 1
        except Exception as exc:
            print(f"  [ERREUR] {exc}")
            failed += 1

    print(f"\nTERMINE : {success} PDF, {total_pages} captures, {failed} erreur(s).")
    print("Dossier :", output_dir)
    return 0 if not failed else 2


if __name__ == "__main__":
    sys.exit(main())
