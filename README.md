# TenderIQ – Tender Intelligence MVP

Local Django REST API and React dashboard for source-linked tender extraction. SQLite stores processed results. Uploaded sources are copied unchanged under `media/source/`; original workspace files are never edited. React is bundled locally, so normal app use does not depend on a CDN.

## Windows setup

Install Python 3.11+ and run these commands in PowerShell from the project folder:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open <http://127.0.0.1:8000/>. Upload multiple PDF, XLSX, XLSM, legacy XLS, CSV, or image files. Limits: 30 files, 25 MB per file, 50 MB total.

If PowerShell blocks activation, use `\.venv\Scripts\python.exe` instead of `python` for each command.

### OCR setup on Windows

OCR is optional. The Python packages are installed with `requirements.txt`, but scanned-page recognition also needs the Tesseract executable. The Tesseract project points Windows users to the third-party UB Mannheim installer: [Tesseract downloads guidance](https://github.com/tesseract-ocr/tessdoc/blob/main/Downloads.md) and [UB Mannheim Windows installer page](https://github.com/UB-Mannheim/tesseract/wiki). Install the 64-bit build with English language data (`eng.traineddata`), then open a new PowerShell and verify:

```powershell
tesseract --version
```

If it is not on PATH, set `TESSERACT_CMD` in `.env` to the full executable path, for example `C:\Program Files\Tesseract-OCR\tesseract.exe`. The app also checks that default location. This workspace did not have Tesseract installed during verification, so OCR execution against the scanned tender pages could not be verified here; the app reports that condition instead of fabricating extracted text.

## Optional frontend rebuild

Node.js is only needed when changing the React source:

```powershell
npm ci
npm run build
```

## Optional AI mode

Basic extraction runs offline with no API key. To enable an OpenAI-compatible chat-completions endpoint, copy `.env.example` to `.env`, set `TENDERIQ_AI_ENABLED=true` and `TENDERIQ_AI_API_KEY`, and optionally set the URL and model. AI-assisted candidates are retained only when their evidence excerpt occurs in the cited uploaded source. Enabling this mode sends tender text to that provider. Leave it disabled for local-only processing.

## API

- `GET /api/health/`
- `POST /api/packages/` multipart form with repeated `files` fields
- `GET /api/packages/<id>/`
- `GET /api/packages/<id>/?export=json`
- `GET /api/packages/<id>/?export=csv`
- `GET /api/sources/<document-id>/` opens an uploaded source document

## Extraction behavior

- PDF text and table extraction via PyMuPDF with page references; XLSX/XLSM via openpyxl; legacy XLS via xlrd; all sheets and row anchors are retained; CSV via Python's standard library.
- OCR uses Pillow and pytesseract when the Tesseract executable is installed and on PATH or configured through `TESSERACT_CMD`. PDF pages are rendered at higher resolution and tested at four orientations. The app reports unreadable pages/images as errors rather than supplying guessed values.
- Reusable classification and rule-based extraction detect pump data sheets, BOQ pump entries, typed bid conditions, and corrigendum table revisions. Technical candidates retain original wording and units alongside normalized measurements, confidence, and traceable source anchors. Bid conditions include the parsed condition type, actual statement, numeric value and unit when explicitly present, confidence, and source. Missing values remain null or carry an explicit not-found status.
- Corrigendum authority is assigned only when supported by an explicit source statement. Change claims preserve both original and revised text.
- Candidate values need human review. Confidence scores are heuristic, not calibrated. PDF tables may flatten; pump applicability and legal/commercial interpretation may need correction. The sample fire-pump data sheets are not present as readable text in the supplied tender PDF.

## Tests

```powershell
python manage.py test
python manage.py check
```

Development settings use a local-only secret and debug mode. Do not expose this server publicly.
