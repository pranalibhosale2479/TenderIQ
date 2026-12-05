import React from "react";
import { createRoot } from "react-dom/client";
const h = React.createElement;
function App() {
  const [files, SF] = React.useState([]),
    [busy, SB] = React.useState(false),
    [pkg, SP] = React.useState(null),
    [err, SE] = React.useState(""),
    [tab, ST] = React.useState("technical");
  function upload(e) {
    e.preventDefault();
    if (!files.length) return;
    SB(true);
    SE("");
    const d = new FormData();
    files.forEach((f) => d.append("files", f));
    fetch("/api/packages/", { method: "POST", body: d })
      .then(async (r) => {
        let b = await r.json();
        if (!r.ok) throw Error(b.error || "Upload failed");
        SP(b);
      })
      .catch((x) => SE(x.message))
      .finally(() => SB(false));
  }
  const result = pkg && pkg.result,
    an = (result && result.analysis) || {};
  function download(fmt) {
    if (!pkg) return;
    const a = document.createElement("a");
    a.href = "/api/packages/" + pkg.id + "/?export=" + fmt;
    a.download = "tenderiq." + fmt;
    a.click();
  }
  function src(s) {
    return s
      ? [
          s.filename +
            (s.page ? " · p. " + s.page : "") +
            (s.sheet ? " · " + s.sheet + (s.row ? " row " + s.row : "") : "") +
            (s.section ? " · " + s.section : ""),
        ]
      : "Unavailable";
  }
  function tbl(rows, headers, render) {
    if (!rows || !rows.length)
      return h(
        "div",
        { className: "empty" },
        "No source-supported items extracted. Missing information remains unavailable.",
      );
    return h(
      "div",
      { className: "table-wrap" },
      h(
        "table",
        null,
        h(
          "thead",
          null,
          h(
            "tr",
            null,
            headers.map((x) => h("th", { key: x }, x)),
          ),
        ),
        h(
          "tbody",
          null,
          rows.map((r, i) => h("tr", { key: i }, render(r, i))),
        ),
      ),
    );
  }
  function td(v) {
    return h(
      "td",
      null,
      v == null || v === ""
        ? h("span", { className: "hint" }, "Unavailable")
        : v,
    );
  }
  function link(s) {
    return h(
      "a",
      {
        className: "source",
        title: (s && s.excerpt) || "",
        href:
          s && s.document_id
            ? "/api/sources/" + s.document_id + "/#page=" + (s.page || 1)
            : undefined,
        target: "_blank",
        rel: "noreferrer",
      },
      src(s),
    );
  }
  return h(
    "div",
    { className: "shell" },
    h(
      "div",
      { className: "top" },
      h("div", { className: "brand" }, "Tender", h("span", null, "IQ")),
      h("div", { className: "tag" }, "Tender intelligence · Local workspace"),
    ),
    h(
      "div",
      { className: "intro" },
      h(
        "div",
        null,
        h("div", { className: "tag" }, "Requirement extraction"),
        h("h1", null, "Tender package review"),
        h(
          "p",
          null,
          "Extract pump specifications and bid conditions with traceable sources.",
        ),
      ),
      h(
        "span",
        { className: "status" },
        result
          ? result.extraction_mode === "basic"
            ? "Basic extraction"
            : "AI assisted"
          : "● Ready · Basic mode",
      ),
    ),
    h(
      "div",
      { className: "grid" },
      h(
        "aside",
        { className: "card" },
        h("h2", null, "Analyze a tender package"),
        h(
          "form",
          { onSubmit: upload },
          h(
            "label",
            { className: "drop" },
            "⇧",
            h("strong", null, "Select package files"),
            h(
              "span",
              null,
              "PDF, Excel, CSV, images · 25 MB each, 50 MB package max",
            ),
            h("input", {
              type: "file",
              multiple: true,
              accept: ".pdf,.xlsx,.xlsm,.xls,.csv,.png,.jpg,.jpeg,.tif,.tiff",
              style: { display: "none" },
              onChange: (e) => SF(Array.from(e.target.files)),
            }),
          ),
          h(
            "div",
            { className: "files" },
            files.length
              ? files.map((f) => f.name).join(" · ")
              : "No files selected",
          ),
          h(
            "button",
            { className: "btn", disabled: busy },
            busy ? "Processing…" : "Extract requirements",
          ),
        ),
        err && h("div", { className: "err" }, err),
        h(
          "div",
          { className: "alert" },
          "Automated extraction is a review aid. Confirm all bid-critical values against the cited original documents.",
        ),
        h(
          "div",
          { className: "hint" },
          "Basic extraction runs locally. OCR requires Tesseract. AI-assisted extraction is opt-in in the local .env file.",
        ),
        result &&
          h(
            "div",
            { style: { marginTop: 18 } },
            h("h2", null, "Package documents"),
            result.documents.map((d, i) =>
              h(
                "div",
                { className: "docrow", key: i },
                h("span", null, d.filename),
                h("span", { className: "badge" }, d.document_type),
                d.errors.length &&
                  h("span", { className: "err" }, d.errors.join("; ")),
              ),
            ),
            h(
              "div",
              { className: "files" },
              result.errors.map((x) => x.filename + ": " + x.error).join("\n"),
            ),
          ),
      ),
      h(
        "main",
        { className: "card" },
        !result
          ? h(
              "div",
              { className: "empty" },
              h("div", { style: { fontSize: 28, marginBottom: 8 } }, "⌕"),
              h("strong", null, "Upload a tender package to begin"),
              h(
                "p",
                null,
                "Your extracted pump requirements and bidding conditions will appear here.",
              ),
            )
          : h(
              React.Fragment,
              null,
              h(
                "div",
                { className: "section-head" },
                h("h2", { style: { margin: 0 } }, "Package analysis"),
                h(
                  "div",
                  null,
                  h(
                    "button",
                    { className: "btn alt", onClick: () => download("json") },
                    "Export JSON ",
                  ),
                  h(
                    "button",
                    {
                      className: "btn alt",
                      style: { marginLeft: 8 },
                      onClick: () => download("csv"),
                    },
                    "Export CSV",
                  ),
                ),
              ),
              h(
                "div",
                { className: "stats" },
                [
                  ["Documents", (result.documents || []).length],
                  ["Pumps", (an.pumps || []).length],
                  [
                    "Technical requirements",
                    (an.technical_requirements || []).length,
                  ],
                  ["Bid conditions", (an.bid_conditions || []).length],
                ].map(([label, value]) =>
                  h(
                    "div",
                    { className: "stat", key: label },
                    h("strong", null, value),
                    h("span", null, label),
                  ),
                ),
              ),
              h(
                "div",
                { className: "tabs" },
                [
                  ["technical", "Technical specifications"],
                  ["bidding", "Bid conditions"],
                  ["changes", "Corrigenda & conflicts"],
                ].map(([k, v]) =>
                  h(
                    "button",
                    {
                      key: k,
                      className: tab === k ? "active" : "",
                      onClick: () => ST(k),
                    },
                    v,
                  ),
                ),
              ),
              tab === "technical"
                ? h(
                    React.Fragment,
                    null,
                    h(
                      "div",
                      { className: "section-head" },
                      h("h3", null, "Detected pumps"),
                      h(
                        "span",
                        { className: "count" },
                        (an.pumps || []).length,
                      ),
                    ),
                    tbl(an.pumps, ["Pump / source label", "Evidence"], (r) => [
                      td(r.label),
                      td(link(r.source)),
                    ]),
                    h(
                      "div",
                      { className: "section-head", style: { marginTop: 24 } },
                      h("h3", null, "Technical requirements"),
                      h(
                        "span",
                        { className: "count" },
                        (an.technical_requirements || []).length,
                      ),
                    ),
                    tbl(
                      an.technical_requirements,
                      [
                        "Pump",
                        "Parameter",
                        "Original value",
                        "Unit",
                        "Normalized",
                        "Status",
                        "Confidence",
                        "Source",
                      ],
                      (r) => [
                        td(r.pump_label || r.pump_id),
                        td(r.field),
                        td(r.value_original),
                        td(r.unit_original),
                        td(
                          r.normalized_value ||
                            (r.numeric_value == null
                              ? "Unavailable"
                              : String(r.numeric_value) +
                                (r.normalized_unit
                                  ? " " + r.normalized_unit
                                  : "")),
                        ),
                        td(
                          h(
                            "span",
                            {
                              className:
                                "badge " +
                                (r.status === "extracted_candidate"
                                  ? "good"
                                  : "warn"),
                            },
                            r.status,
                          ),
                        ),
                        td(
                          r.confidence == null
                            ? "Unavailable"
                            : Math.round(r.confidence * 100) + "%",
                        ),
                        td(link(r.source)),
                      ],
                    ),
                  )
                : tab === "bidding"
                  ? h(
                      React.Fragment,
                      null,
                      h(
                        "div",
                        { className: "section-head" },
                        h("h3", null, "Bidding conditions"),
                        h(
                          "span",
                          { className: "count" },
                          (an.bid_conditions || []).length,
                        ),
                      ),
                      tbl(
                        an.bid_conditions,
                        [
                          "Condition",
                          "Actual requirement",
                          "Value",
                          "Unit",
                          "All values / milestones",
                          "Status",
                          "Confidence",
                          "Source",
                        ],
                        (r) => [
                          td(r.condition_type),
                          td(r.actual_requirement || r.original_statement),
                          td(r.numeric_value),
                          td(r.unit),
                          td(
                            r.condition_type === "payment_terms"
                              ? (r.payment_milestones || [])
                                  .map(
                                    (m) =>
                                      m.milestone +
                                      " — " +
                                      [
                                        (m.percentages || [])
                                          .map(
                                            (v) =>
                                              v.value +
                                              "% " +
                                              (v.applies_to || ""),
                                          )
                                          .join(" + "),
                                        (m.other_values || [])
                                          .map(
                                            (v) =>
                                              "Other stated value: " +
                                              v.value +
                                              " " +
                                              v.unit,
                                          )
                                          .join(", "),
                                      ]
                                        .filter(Boolean)
                                        .join("; "),
                                  )
                                  .join("; ")
                              : (r.numeric_values || [])
                                  .map(
                                    (v) =>
                                      v.value +
                                      " " +
                                      v.unit +
                                      " (" +
                                      v.context +
                                      ")",
                                  )
                                  .join("; "),
                          ),
                          td(
                            h(
                              "span",
                              {
                                className:
                                  "badge " +
                                  (["revised", "extracted"].includes(r.status)
                                    ? "good"
                                    : "warn"),
                              },
                              r.status,
                            ),
                          ),
                          td(
                            r.confidence == null
                              ? "Unavailable"
                              : Math.round(r.confidence * 100) + "%",
                          ),
                          td(link(r.source)),
                        ],
                      ),
                    )
                  : h(
                      React.Fragment,
                      null,
                      h(
                        "div",
                        { className: "section-head" },
                        h("h3", null, "Corrigenda detected"),
                        h(
                          "span",
                          { className: "count" },
                          (an.corrigenda || []).length,
                        ),
                      ),
                      tbl(
                        an.corrigenda,
                        ["Document", "Reference", "Change", "Status", "Source"],
                        (r) => [
                          td(r.filename),
                          td(r.reference),
                          td(r.summary),
                          td(h("span", { className: "badge warn" }, r.status)),
                          td(link(r.source)),
                        ],
                      ),
                      h(
                        "div",
                        { className: "section-head", style: { marginTop: 24 } },
                        h("h3", null, "Conflicts"),
                        h(
                          "span",
                          { className: "count" },
                          (an.conflicts || []).length,
                        ),
                      ),
                      tbl(
                        an.conflicts,
                        [
                          "Change",
                          "Status",
                          "Original source",
                          "Revised source",
                        ],
                        (r) => [
                          td(r.summary),
                          td(r.status),
                          td(link(r.original_source)),
                          td(link(r.revised_source)),
                        ],
                      ),
                    ),
              h(
                "div",
                { className: "hint", style: { marginTop: 18 } },
                "Extraction mode: " +
                  result.extraction_mode +
                  ". Values marked uncertain require review. Null values are not inferred.",
              ),
            ),
      ),
    ),
  );
}
createRoot(document.getElementById("root")).render(h(App));
