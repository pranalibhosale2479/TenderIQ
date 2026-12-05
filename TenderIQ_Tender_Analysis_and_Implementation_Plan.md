# TenderIQ – Tender Package Analysis and Implementation Plan

**Challenge:** 2 – Tender Requirement Extraction  
**Inspection date:** 4 December 2026  
**Project folder:** `C:\Users\prana\OneDrive\Desktop\TenderIQ`

## 1. Inspection outcome

The tender package is present under `tender_01/`. The inventory contains four PDFs, two Excel workbooks, and two raster drawing files. The separate root-level `Analyzer-Tensor-Round1-Tender-Challenge.pdf` is the challenge brief, not a tender source.

| Requested inventory | Result |
|---|---|
| PDFs | Four: main tender, corrigendum, scanned Annex-A site data, scanned Annex-F existing pump reference |
| Excel workbooks | Two: BOQ Schedule-B and Annex-B raw-water quality report |
| Scans / images | Two scanned PDFs plus `DMC-WTP-HYD-03.png` and `HYD-05 clear water.jpg` drawings |
| Other drawings / formats | No CAD, DOCX, or CSV files found |

The main tender PDF has 26 pages and the corrigendum has one page. Annex-A and Annex-F have no embedded text; neither did the drawing images in this environment. OCR could not read them because the Tesseract executable was unavailable. Their content remains unavailable and is flagged for review. Sample-specific findings and source references are in Section 8.

## 2. Findings that require source documents

For any package, extract the following only when supported by tender text, a workbook cell, or a drawing/table; otherwise return null or an explicit unavailable status:

- Pump-wise requirements: service/duty, quantity, flow, head, speed, power, efficiency, construction/materials, seals, motors, standards, tests, accessories, spares, and guarantees.
- Bid conditions: tender/lot structure, bid validity, submission mode, opening schedule, site visit, pre-bid meeting, taxes, delivery, payment, performance security, and liquidated damages.
- Eligibility: experience, turnover, similar supplies, manufacturer/OEM authorization, registrations, certifications, and documentary evidence.
- Commercial values and dates: EMD amount/form/exemption, tender fee, submission deadline, clarification cutoff, opening date/time/time zone, and validity periods.
- Required documents and forms, including declarations, schedules, certificates, and signed annexures.
- Corrigenda/addenda, superseded clauses, and unresolved inconsistencies across documents.

An extraction should distinguish `not_found_in_reviewed_sources` from `not_reviewed`, `illegible`, and `conflict`; absence of evidence in one file must not be presented as absence from the complete tender package.

## 3. Proposed scalable processing architecture

Use a document-package pipeline with immutable source preservation, explicit provenance, and reviewable extraction stages:

1. **Package intake and manifest** – Accept a package of files; assign stable package/document IDs; record original filename, byte size, detected MIME/type, checksum, and intake time. Keep originals read-only and associate every derivative with its source checksum.
2. **Classification and version grouping** – Detect PDF, office workbook/document, image, and CAD/drawing formats. Identify likely tender notice, technical specification, BOQ, eligibility forms, annexures, addenda/corrigenda, and drawings. Group revisions and related files without assuming filename order is authoritative.
3. **Content extraction by format** – Extract PDF text and page geometry; parse Excel values, formulas, merged cells, hidden sheets/rows/columns and cell coordinates; use OCR for image-only pages; extract tables and drawing text/title blocks where supported. Preserve layout and raw text alongside normalized representations.
4. **Quality assessment and routing** – Score text/OCR quality per page or sheet. Route low-confidence pages, handwriting, poor scans, complex tables, and drawing-dependent values to human review. Do not silently drop unreadable content.
5. **Structural segmentation** – Detect document sections, clauses, tables, schedules, page/sheet ranges, headings, and clause numbers. Retain hierarchy and exact source anchors.
6. **Requirement extraction** – Extract atomic claims into a controlled taxonomy: pump technical, commercial, eligibility, schedule, security/EMD, submission documents, inspection/testing, delivery, warranty, and legal conditions. Preserve exact wording and units; normalized values are additional fields, never replacements.
7. **Pump/equipment resolution** – Resolve references to pump tags, item/lot numbers, service names, and shared schedules. Link requirements only when the source supports the relationship; represent shared, conditional, and unresolved applicability explicitly.
8. **Amendment and conflict analysis** – Link addenda/corrigenda to affected clauses, compare old/new values, and calculate effective status only when authority and chronology are supported. Keep original and revised claims, source references, and unresolved conflicts.
9. **Validation and review** – Apply schema, type, unit, date, cross-reference, completeness, and contradiction checks. Human reviewers confirm critical bid gates, dates, monetary values, eligibility, and low-confidence/ambiguous technical values.
10. **Package output and audit** – Emit versioned JSON plus a human-readable review report. Record extractor/model/version, processing time, validation results, reviewer decisions, and source hashes. Support reprocessing when a new corrigendum arrives without overwriting prior audit history.

For scale, make parsing and extraction workers stateless and queue-driven, store originals and derived artifacts separately, and persist package/document/requirement records in a database with full-text search. Keep provider-specific OCR/LLM adapters behind interfaces; make taxonomy, prompts, unit dictionaries, and validation rules versioned configuration. Gate downstream bidding decisions on review status rather than raw model output.

## 4. Proposed requirement JSON shape

The following is a schema proposal, not extracted tender data. Required fields should still permit explicit unknown states. Each atomic requirement carries one or more source anchors and an extraction status.

```json
{
  "schema_version": "1.0.0",
  "package": {
    "package_id": "<stable-id>",
    "title": null,
    "authority": null,
    "tender_reference": null,
    "source_manifest": [
      {
        "document_id": "<stable-id>",
        "filename": "<original-filename>",
        "media_type": "<detected-type>",
        "sha256": "<checksum>",
        "document_kind": "unknown",
        "revision_label": null
      }
    ]
  },
  "entities": {
    "pumps": [
      {
        "pump_id": "<stable-id>",
        "source_label": "<verbatim-tag-or-item-label>",
        "service": null,
        "quantity": null,
        "applicability_status": "unknown",
        "requirement_ids": []
      }
    ]
  },
  "requirements": [
    {
      "requirement_id": "<stable-id>",
      "category": "technical | eligibility | commercial | schedule | emd | document | delivery | testing | warranty | legal | other",
      "subcategory": null,
      "statement_original": "<verbatim supporting text or faithful excerpt>",
      "value_original": null,
      "unit_original": null,
      "value_normalized": null,
      "unit_normalized": null,
      "operator": null,
      "applies_to": {
        "pump_ids": [],
        "lot_ids": [],
        "scope": "unknown"
      },
      "status": "extracted | uncertain | conflict | superseded | not_found_in_reviewed_sources | not_reviewed | illegible",
      "confidence": null,
      "uncertainty_note": null,
      "source_refs": [
        {
          "document_id": "<manifest-document-id>",
          "filename": "<original-filename>",
          "page": null,
          "page_label": null,
          "sheet": null,
          "cell_range": null,
          "section_heading": null,
          "clause_id": null,
          "table_or_figure": null,
          "drawing_view_or_zone": null,
          "text_anchor": null,
          "bounding_box": null,
          "source_excerpt": "<short evidence excerpt>"
        }
      ],
      "revision": {
        "document_revision": null,
        "effective_from": null,
        "supersedes_requirement_ids": [],
        "amendment_status": "unknown"
      },
      "validation": {
        "checks": [],
        "review_status": "pending"
      }
    }
  ],
  "amendments": [
    {
      "amendment_id": "<stable-id>",
      "document_id": "<manifest-document-id>",
      "issued_date": null,
      "affected_requirement_ids": [],
      "change_summary": null,
      "authority_basis": null,
      "status": "unresolved"
    }
  ],
  "package_checks": [],
  "processing": {
    "processed_at": null,
    "extractor_versions": {},
    "human_review": "pending"
  }
}
```

### Schema and provenance rules

- Use `null` for an unknown value, with a status/reason; never fill a plausible default.
- Keep exact text and exact units (`m3/h`, `m³/hr`, `bar`, `kg/cm²`, etc.) as written. A conversion belongs only in `value_normalized` / `unit_normalized` with conversion metadata and validation.
- Use page numbers as printed and PDF physical page index when they differ; retain both where possible. Excel references must include sheet and cell/range. Drawings need sheet number, title/revision, and view/zone or coordinates when available.
- Cite every extracted claim. Where a value is inferred from a table heading, cross-reference, or drawing, record the evidence and mark the inference/uncertainty.
- Represent conflicts as separate sourced claims linked by a conflict check; do not collapse them into one value. Preserve each revision and explain why one is considered effective, or leave it unresolved.
- Store confidence as a calibrated score only if calibration exists; otherwise use a qualitative level and explicit uncertainty reason. A model confidence number alone is not validation.

## 5. Technical challenges and validation requirements

| Challenge | Required handling / validation |
|---|---|
| Scanned, skewed, faint, rotated, or mixed-language pages | Page-level OCR quality; retain page image; flag low legibility; manually verify critical values and dates |
| Dense tables, split tables, footnotes, merged Excel cells | Preserve row/column/cell relationships; check units and headings; trace continuation pages and footnotes |
| Similar pump tags and shared schedules | Maintain explicit equipment IDs and applicability links; flag orphaned or ambiguous references |
| Inconsistent units and notation | Preserve source units; dimension-aware conversion with documented factors; reject dimensionally invalid conversions |
| Dates, time zones, and extensions | Store exact source text, parsed date/time, timezone if stated, and source; compare amendments; flag ambiguous date formats |
| EMD and financial conditions | Capture amount, currency, form, beneficiary, validity, exemption rules, and proof separately; verify arithmetic only when supported |
| Eligibility thresholds and lookback periods | Capture operator, period, count, evidence type, and “similar work” definition; avoid converting prose to a pass/fail without a supplier profile |
| Amendments and precedence clauses | Build document/revision relationships; compare exact clauses; apply precedence only with source support; unresolved conflicts remain visible |
| Missing cross-referenced annexures | Record a missing-source check with the reference and required file; do not mark requirement as absent |
| Drawings and image-dependent dimensions | OCR/title block and drawing-capable review; cite sheet/view; flag scale-based measurements as uncertain unless dimensioned |
| False extraction or unsupported normalization | Every field must trace to evidence; schema and rule checks; sampled human audit and mandatory review of bid-critical fields |

Minimum automated checks should include: JSON schema validity; valid source document IDs; at least one source reference for every extracted claim; valid page/sheet/cell anchors; allowed status/category values; quantity/value type consistency; unit dimension compatibility; duplicate clause detection; conflicting date/value detection; requirement-to-pump link integrity; and amendment links to existing claims. Human acceptance should be recorded separately from machine extraction.

## 6. Proposed implementation plan

### Phase 0 – Package readiness

- Add a sample tender package to the project input area, keeping originals read-only.
- Confirm supported file types, language(s), expected volume, and whether drawings/CAD are in scope.
- Agree initial taxonomy, review roles, output format, and meaning of “effective” when amendments conflict.

### Phase 1 – Source ingestion and evidence model

- Implement package manifest, checksums, immutable source storage, document classification, and extraction job tracking.
- Define versioned JSON schema and provenance anchors before extracting requirements.
- Produce an inventory and page/sheet quality report for each package.

### Phase 2 – Parsers and structured extraction

- Add PDF text/table extraction, Excel cell/formula parsing, and OCR for scans.
- Add section/table segmentation and taxonomy-guided extraction for pump specs and bid conditions.
- Build source citation enforcement and uncertainty states into the extraction contract.

### Phase 3 – Reconciliation and review workflow

- Detect amendments, conflicting claims, missing referenced documents, and ambiguous equipment applicability.
- Create reviewer queues for critical fields and low-quality evidence; retain corrections and audit trail.
- Generate a package summary and pump-wise comparison view from reviewed claims.

### Phase 4 – Evaluation and controlled rollout

- Build a gold-labelled set covering clean PDFs, scans, spreadsheets, tables, addenda, and drawings.
- Measure field-level precision/recall, citation accuracy, unit/date parsing accuracy, and conflict detection separately.
- Set acceptance thresholds per field risk; block automatic “ready to bid” status when critical facts are unresolved.
- Add regression cases for corrected extraction errors and new document layouts before expanding formats/languages.

## 7. Immediate next step

Place the tender package files in this project folder (or provide their location). Then inventory and analyse the actual PDFs, workbooks, scans, and drawings, and replace the unavailable sample findings above with evidence-backed, page/sheet-referenced results. No tender values have been assumed in this report.

## 8. Reinspection after the dataset was copied into the workspace

The earlier folder-empty result was accurate only at the first inspection. The dataset was subsequently added under `tender_01/`; these findings supersede the earlier inventory section.

### Inventory

| File | Type / useful contents |
|---|---|
| `NIT_Tender_Document_WTP45_Vol-I.pdf` | 26-page digital tender, technical clauses and data sheets DS-01 to DS-05 |
| `Corrigendum_01_dt_01.12.2026.pdf` | 1-page digital corrigendum with four table rows |
| `Annex-A site data.pdf` | 2-page scanned site annex; no embedded text |
| `Annex F existing pumps.pdf` | 1-page scanned reference annex; no embedded text |
| `BOQ_Schedule-B.xlsx` | Four sheets: Abstract, Schedule-B, Notes, and superseded `Rev0_draft` |
| `AnnexB_RWQ_report.xlsx` | Two sheets: Monthly Results and IS 10500 Limits |
| `DMC-WTP-HYD-03.png`, `HYD-05 clear water.jpg` | Two drawing images; OCR engine executable was not present during inspection |

### Pump-wise source findings

The main tender data sheets identify five detailed pump types; the BOQ additionally identifies the three fire-pump types. Sample values below are source-derived candidate requirements and still require engineering review. Original units are retained.

| Pump / tags | Quantity | Source-backed examples |
|---|---|---|
| DS-01 Raw water, RWP-101–104 | 4 (3 working + 1 standby) | 685 m3/hr; 52 m rated head; operating head 46–55 m; speed ≤1500 rpm; minimum pump efficiency 82%; motor not less than 160 kW. [Tender pp. 17](tender_01/NIT_Tender_Document_WTP45_Vol-I.pdf) |
| DS-02 Clear water, CWP-201–203 | 3 (2 working + 1 standby) | 285 LPS; revised rated head 72 m and operating range 68–76 m; 1480 rpm; pump efficiency ≥85%; 280 kW, 3.3 kV motor. [Tender p. 18](tender_01/NIT_Tender_Document_WTP45_Vol-I.pdf), [corrigendum p. 1](tender_01/Corrigendum_01_dt_01.12.2026.pdf) |
| DS-03 Filter backwash, BWP-301–302 | 2 (1 working + 1 standby) | 1620 m3/hr; 18 m head; 980 rpm; efficiency ≥82%; 132 kW, 415 V motor. [Tender p. 19](tender_01/NIT_Tender_Document_WTP45_Vol-I.pdf) |
| DS-04 PAC dosing, DP-401–403 | 3 (2 working + 1 standby) | Revised adjustable capacity 0–315 LPH; design discharge pressure 6 kg/cm2(g); 10:1 turndown; PVDF liquid end; 0.37 kW motor. [Tender p. 20](tender_01/NIT_Tender_Document_WTP45_Vol-I.pdf), [corrigendum p. 1](tender_01/Corrigendum_01_dt_01.12.2026.pdf) |
| DS-05 Wash-water recovery, SDP-501–502 | 2 (1 working + 1 standby) | 120 m3/hr; 22 m head; non-clog submersible; 15 kW motor; IP68. [Tender p. 21](tender_01/NIT_Tender_Document_WTP45_Vol-I.pdf) |
| DS-06 to DS-08 Fire pumps | One each per BOQ | Main electric: 2850 LPM at 70 MWC, 55 kW; diesel standby: 2850 LPM at 70 MWC; jockey: 180 LPM at 80 MWC, 7.5 kW. Source is [BOQ Schedule-B, Schedule-B sheet rows 34–36](tender_01/BOQ_Schedule-B.xlsx); their detailed data sheets were not extractable from the blank p. 22 in this PDF. |

### Bidding and revision findings

- **EMD:** Rs. 18,50,000, by online payment or scheduled-bank guarantee; physical EMD/tender-fee documents are due within three working days after bid close. Tender p. 3 and p. 5.
- **Bid dates revised by corrigendum:** submission moved from 15-12-2026 15:00 hrs to **29-12-2026 15:00 hrs**; technical opening moved from 17-12-2026 15:30 hrs to **31-12-2026 15:30 hrs**. Corrigendum p. 1.
- **Other critical criteria:** average annual turnover across FY 2023–24 to FY 2025–26; completed similar works in the preceding seven years; OEM authorisations and 10-year spare-parts undertaking where bidder is not manufacturer; pump test-bed and proven-design conditions. Tender p. 7; exact thresholds and supporting forms should be checked against the full clauses before bid qualification.
- **Contract items:** 15-month completion including monsoon; 24-month defect-liability period; 12-month comprehensive O&M after commissioning; 180-day bid validity. Tender p. 3.
- **Corrigendum:** clear-water rated head changed 68 m → 72 m and operating range 64–72 m → 68–76 m; PAC capacity changed 0–250 LPH → 0–315 LPH; dates extended as above. The corrigendum itself says it prevails over corresponding original provisions and references Section IV, Clause 4.3.
- **Not readable by available OCR:** Annex-A, Annex-F, both drawing images, and the content of tender p. 22. Those sources may contain further site levels, dimensions, or pump data; the MVP flags them unavailable rather than guessing.

These findings are also used as runtime regression targets; the application continues to cite original source files and does not rewrite them.
