"""Step 2: test OCR on your own photos and feed the result to the transliterator.

Usage:
    python ocr_test.py samples                 # OCR every image in ./samples
    python ocr_test.py samples --truth truth   # also score against truth/<image name>.txt
    python ocr_test.py samples --lang fil+eng  # needs fil.traineddata installed

Writes results.csv with one row per image (handy for your evaluation chapter).
"""
import argparse
import csv
import difflib
import os
import sys
from pathlib import Path

import cv2
import pytesseract

from baybayin import to_baybayin

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
WINDOWS_TESSERACT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
ROOT = Path(__file__).resolve().parent
BUNDLED_TESSERACT = ROOT / "vendor" / "tesseract"


def configure_tesseract():
    """Select the Render-bundled binary, or the standard Windows install."""
    bundled_binary = BUNDLED_TESSERACT / "tesseract"
    if bundled_binary.is_file():
        pytesseract.pytesseract.tesseract_cmd = str(bundled_binary)
        os.environ["TESSDATA_PREFIX"] = str(BUNDLED_TESSERACT / "tessdata")
    elif os.name == "nt" and os.path.exists(WINDOWS_TESSERACT):
        pytesseract.pytesseract.tesseract_cmd = WINDOWS_TESSERACT


def preprocess(img):
    """Grayscale -> upscale small images -> denoise -> Otsu threshold."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if gray.shape[1] < 1200:
        scale = 1200 / gray.shape[1]
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    gray = cv2.fastNlMeansDenoising(gray, None, 15, 7, 21)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return binary


def run_ocr(img, lang):
    """Return (text, mean word confidence 0-100)."""
    configure_tesseract()
    data = pytesseract.image_to_data(img, lang=lang, output_type=pytesseract.Output.DICT)
    words, confs = [], []
    for text, conf in zip(data["text"], data["conf"]):
        if text.strip() and float(conf) >= 0:
            words.append(text.strip())
            confs.append(float(conf))
    mean_conf = sum(confs) / len(confs) if confs else 0.0
    return " ".join(words), mean_conf


def similarity(a, b):
    """0-1 similarity between two strings (1 = identical), ignoring case/whitespace."""
    norm = lambda s: " ".join(s.lower().split())
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("images", help="folder of images")
    ap.add_argument("--lang", default="eng", help="tesseract language, e.g. eng or fil+eng")
    ap.add_argument("--truth", help="folder of <image name>.txt files with the correct text")
    args = ap.parse_args()

    folder = Path(args.images)
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_EXTS)
    if not files:
        sys.exit(f"No images found in {folder}")

    rows = []
    for path in files:
        img = cv2.imread(str(path))
        if img is None:
            print(f"! could not read {path.name}")
            continue

        raw_text, raw_conf = run_ocr(img, args.lang)
        pre_text, pre_conf = run_ocr(preprocess(img), args.lang)
        best_name, best_text = ("preprocessed", pre_text) if pre_conf >= raw_conf else ("raw", raw_text)

        row = {
            "image": path.name,
            "raw_conf": round(raw_conf, 1),
            "pre_conf": round(pre_conf, 1),
            "best": best_name,
            "ocr_text": best_text,
            "baybayin": to_baybayin(best_text),
        }

        if args.truth:
            truth_file = Path(args.truth) / (path.stem + ".txt")
            if truth_file.exists():
                truth = truth_file.read_text(encoding="utf-8")
                row["raw_similarity"] = round(similarity(raw_text, truth), 3)
                row["pre_similarity"] = round(similarity(pre_text, truth), 3)

        rows.append(row)
        print(f"\n=== {path.name}  (raw conf {raw_conf:.0f}, preprocessed conf {pre_conf:.0f}, using {best_name})")
        print("OCR     :", best_text)
        print("Baybayin:", row["baybayin"])
        if "pre_similarity" in row:
            print(f"Accuracy vs truth: raw {row['raw_similarity']:.0%}, preprocessed {row['pre_similarity']:.0%}")

    if rows:
        fields = list(dict.fromkeys(k for r in rows for k in r))
        with open("results.csv", "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        print(f"\nSaved {len(rows)} rows to results.csv")


if __name__ == "__main__":
    main()
