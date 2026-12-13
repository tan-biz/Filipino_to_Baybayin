#!/usr/bin/env bash
set -euo pipefail

# Render's native Python image does not include Tesseract. Bundle a pinned,
# statically linked Linux x86_64 build and English trained data in the app tree.
version="tesseract-5.5.5"
release="https://github.com/DanielMYT/tesseract-static/releases/download/${version}"
destination="vendor/tesseract"

mkdir -p "${destination}/tessdata"
curl --fail --location --silent --show-error --retry 3 \
  "${release}/tesseract.x86_64" \
  --output "${destination}/tesseract"
curl --fail --location --silent --show-error --retry 3 \
  "${release}/license.tesseract.txt" \
  --output "${destination}/license.tesseract.txt"
curl --fail --location --silent --show-error --retry 3 \
  "${release}/license.libraries.txt" \
  --output "${destination}/license.libraries.txt"
curl --fail --location --silent --show-error --retry 3 \
  "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/eng.traineddata" \
  --output "${destination}/tessdata/eng.traineddata"
curl --fail --location --silent --show-error --retry 3 \
  "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/LICENSE" \
  --output "${destination}/tessdata/LICENSE"

chmod 755 "${destination}/tesseract"
TESSDATA_PREFIX="${destination}/tessdata" "${destination}/tesseract" --list-langs
