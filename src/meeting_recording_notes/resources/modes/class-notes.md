# Class notes mode (lightweight workflow)

Turn a complete lecture/class transcript or user-provided course notes into study material for understanding, self-testing, and review. This mode supports six methods: Cornell, Outline, QEC, Charting, Flow, and Feynman (as an overlay). It never imposes meeting decision/requirement/action sections or the meeting seven-category evidence-card schema. Write notes in the language requested by the operator.

## Triggers, source_kind, and boundaries

- Trigger on lecture, course, or class recordings/text where the operator asks for class notes, Cornell/outline/QEC notes, lecture summaries, or exam-review notes.
- `source_kind="transcript"`: the complete class transcript (pasted text or external ASR output). `source_kind="provided_notes"`: notes or textbook text supplied directly by the user, parsed as `md` or `txt`, which becomes the sole source of truth.
- Upstream adapters (audio ASR or subtitle extraction) only retrieve complete source text and metadata. They must not auto-archive to a note library or replace the transcript with a generated summary/blog. Return full text and continue here.
- Input completeness follows the shared contract: pass `source_text` and `no_permission_ranges` to the reviewer. For `source_kind="provided_notes"`, fidelity and coverage are judged relative to the supplied text, not an external transcript; never add outside textbook facts. Use `speaker_heading_levels` when Markdown headings mark speakers.
- Homework or tasks explicitly assigned in the source may be recorded faithfully inside a relevant knowledge point or a short homework section, without inventing owners or producing an action-item table.
- Final deliverables never contain `【?】`, `[?]`, fullwidth/spaced variants, or `待核实`/`待确认` markers; verify or remove uncertain ASR fragments before creating a formal candidate. In formal candidates use `“…”` or `「…」` only for verbatim quotes entered in `quote-ledger.json` (internal `……` in a fragment stays verbatim; use one `…` only at deletion boundaries); use bold for term emphasis and `《》` for titles.

## Step 0: Method and metadata

- If the operator names a primary method, use it. Feynman alone is an overlay: if only "Feynman" is requested, pair it with the best-matching primary method (default Outline or Cornell) and state that choice; even a focused concept card keeps a minimal primary-note skeleton.
- If unspecified, recommend from content features:

| Content feature | Recommended method |
| --- | --- |
| Core concepts and self-testing; unsure which to pick | Cornell |
| Clear hierarchy, dense facts, STEM derivations | Outline |
| Argumentation, critical thinking, essays | QEC |
| Many comparisons, data, or timelines | Charting |
| Causal chains, processes, concept evolution | Flow |
| 1–3 especially hard core concepts | Feynman overlay on any primary method |

- Put the method note in a fixed position immediately after the H1 and before the overview, as a blockquote: `> Method: <Method> (<one content-based reason>)` (or localized equivalent).
- Subject, course name, date, and duration appear only when known; omit unknown fields entirely rather than leaving placeholders or "unknown".
- Default output is Markdown. Convert to PDF/Word/PPT only after Markdown review passes, using an operator-chosen external tool. If converting Mermaid flowcharts, verify renderer support or convert the flow to an image/table first.

## Step 1: Six methods

Templates below show structure. Replace every sample line with source-grounded content and leave no bracket prompts or standalone ellipses. Use text labels instead of emoji.

### 1. Cornell

Best all-purpose method for concept self-testing. In table cells use `<br>` for line breaks and escape pipes as `\|`.

```markdown
# Session topic

> Method: Cornell (core concepts suit cue-question self-testing)
> One-sentence overview

| Cue / question | Notes |
| --- | --- |
| Keyword or self-test question | Matching definition, derivation, or example |

**Summary:** 2–3 sentences synthesizing the session
```

### 2. Outline

Best for clear hierarchies, dense information, and step-by-step derivations. Use headings or nested bullets for hierarchy without emoji.

```markdown
# Session topic

> Method: Outline (clear hierarchy and multiple derivation steps)

- Main point
  - Definition and principle
  - Derivation or steps
  - Concrete example or detail
  - **Instructor-stated focus:** only when explicitly stated in the source
```

### 3. QEC (Question–Evidence–Conclusion)

Best for argumentation, critical thinking, and paper frameworks. `Q1`, `Q2` are structural labels and do not need to come from source numbers.

```markdown
# Session topic

> Method: QEC (the session builds arguments around core questions)

## Q1: Core question posed or implied by the instructor

- **Evidence:** Supporting facts, arguments, or citations
- **Conclusion:** One clear conclusion drawn from that evidence
```

### 4. Charting (matrix comparison)

Best for parallel comparisons, datasets, or timelines. Dimensions are columns, items are rows; escape pipes inside cells.

```markdown
# Comparison of session topics

> Method: Charting (multiple items compared along shared dimensions)

| Item / dimension | Dimension A | Dimension B |
| --- | --- | --- |
| Item one | Value or trait | Value or trait |

**Key takeaway:** The most memorable difference or pattern in the table
```

### 5. Flow (causal/concept flow)

Best for causal chains, processes, and concept evolution. In Mermaid, wrap labels containing parentheses or special characters in double quotes. Keep relationship labels concise.

```markdown
# Concept flow for session topic

> Method: Flow (emphasizes causal chains and concept evolution)
```

```mermaid
flowchart LR
  A(["Concept A"]) -->|leads to| B(["Concept B"])
  B -->|raises| C(["Concept C"])
```

```markdown
**Key node notes:**
- **Concept A:** One-sentence explanation
```

### 6. Feynman (overlay, 1–3 hard concepts)

Attach Feynman paragraphs to 1–3 difficult concepts on top of a primary method; do not use them as an unanchored replacement for the whole note.

```markdown
### Plain-language grasp: Core concept

Learning aid (AI analogy, not the instructor's example): Explain the internal logic with an everyday situation so a newcomer can follow it, without adding external subject facts, numbers, or unverified mechanisms.

> **In one sentence:** A single plain-language sentence for the concept
```

- Prefer analogies already present in the source. A self-created everyday analogy is allowed only to clarify the original concept and must carry the inline AI learning-aid label; never transfer properties of the analogy object into unstated formulas or facts.
- Add `> **Still unclear:** specific gap` only when a genuine gap remains after simplification; omit the line when there is none.
- Label instructor-stated exam emphasis as source-stated (with its source wording); label AI-selected review priorities explicitly as AI learning-aid hints, never as official exam scope.

## Step 2: Lightweight programmatic gates

Direct quotations from the instructor or provided text go into `quote-ledger.json` using the same schema as interview mode: top-level `{"quotes": [...]}`, each item with non-empty `quote`, non-empty `speaker`, and non-empty `fragments` of `{"text", "segment_ids"}`, with single `…` marking allowed filler omissions. Use `{"quotes": []}` when there are no direct quotes. Pass `speaker_aliases` when mapping raw speaker labels or `segment_id` values to display names. Verify definitions, formulas, terms, dates, and numbers against `source_text` (or supplied notes for `provided_notes`).

Both `source_kind` values run the full structural Markdown checks: `validate_light_markdown` masks code-fence lines (so Mermaid blocks are allowed and their brackets are not template placeholders) and checks uncertainty markers, HTML comments, `{{...}}` and named bracket placeholders, `YYYY-MM-DD`, TBD/TODO/FIXME, standalone ellipses, segment-ID leaks, duplicate heading paths, and table column counts.

```python
from meeting_recording_notes import (
    create_light_run_dir,
    validate_light_markdown,
    validate_light_review,
    verify_quote_ledger,
    write_text_no_overwrite,
)

run_dir = create_light_run_dir("note-runs", "class", course_date, short_name)
source_kind = "transcript"  # or "provided_notes"

write_text_no_overwrite(run_dir / "candidate-v1.md", candidate)
md_issues = validate_light_markdown(candidate, mode="class", source_kind=source_kind)
quote_issues = verify_quote_ledger(
    quote_ledger,
    segments,
    speaker_aliases=speaker_aliases,
    candidate_markdown=candidate,
    source_text=source_text,
)
assert not md_issues, md_issues
assert not quote_issues, quote_issues
```

Record `writers`, `organizers`, `reviewers`, and `forbidden_reviewer_ids = writers + organizers` in `review-participants.json` inside `run_dir`, along with `source/`, normalized transcript, `quote-ledger.json`, and optional `speaker-map.json`. `create_light_run_dir` and `write_text_no_overwrite` both raise `FileExistsError` on collisions and never overwrite existing paths.

## Step 3: Independent review and versioned delivery

Dispatch a fresh reviewer who wrote neither the candidate nor the ledger/organization, supplying every input in `light-review.md`: full `segments` and `source_text`, `no_permission_ranges`, `source_kind`, candidate, quote ledger, the three hashes (`candidate_sha256`, `quote_ledger_sha256`, `source_sha256`), `reviewer_id`, `forbidden_reviewer_ids`, `expected_mode="class"`, and `review-participants.json`. For `source_kind="transcript"` the reviewer checks full-transcript coverage; for `source_kind="provided_notes"` the reviewer checks coverage relative to the provided text.

Save each raw report verbatim to `reviews/light-review-v1.json` (then `v2`, …) with `write_text_no_overwrite`, and gate it:

```python
review_issues = validate_light_review(
    report=report,
    candidate_markdown=candidate,
    reviewer_id=reviewer_id,
    forbidden_reviewer_ids=forbidden_ids,
    expected_mode="class",
    quote_ledger=quote_ledger,
    source_text=source_text,
)
review_passed = not review_issues and report.get("pass") is True
assert review_passed, review_issues
```

Promote a version to canonical `candidate.md` and `light-review.json` in `run_dir` only after `review_passed` is True, keeping every historical `candidate-vN.md` and `reviews/light-review-vN.json` and archiving any prior canonical under its version number first. Deliver to the operator-chosen path with `write_text_no_overwrite` (suggested `YYYY-MM-DD <topic>.md`); if it raises `FileExistsError`, choose a new versioned name or ask before replacing anything. Process artifacts stay in `run_dir`, and writing to a note vault is always a separate explicitly confirmed task.
