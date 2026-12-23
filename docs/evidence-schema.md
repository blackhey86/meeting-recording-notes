# Evidence schema, states, and anomaly history

Use the packaged `resources/prompts/evidence-extraction.md` prompt for every chunk. This document is the authoritative structural and state contract.

## Chunk card

```json
{
  "chunk_id": "chunk-0001",
  "topic": "Fictional pilot",
  "unit_or_speaker": "Project team",
  "facts": [],
  "decisions": [],
  "proposals": [],
  "leadership_requirements": [],
  "actions": [],
  "open_questions": [],
  "uncertainties": []
}
```

`chunk_id`, `topic`, `unit_or_speaker`, and all seven category arrays are required. Use empty strings for unknown topic or unit/speaker. Fill `unit_or_speaker` with the explicit unit or speaker when stated; when raw speaker labels are missing, identical across multiple speakers (such as a shared device label), or inconsistent with the dialogue, you may use a concise functional role label in `unit_or_speaker` and `text` attribution (such as `facilitator` or `operations side`, without unconfirmed surnames). Never fabricate the raw speaker identity or an action owner from role labels alone.

Validate each card before marking its chunk successful:

```python
from meeting_recording_notes import validate_evidence_card

issues = validate_evidence_card(card, chunk_id)
```

## Item fields

All items require:

| Field | Contract |
| --- | --- |
| `id` | Stable, nonempty, unique string within the meeting evidence |
| `text` | Nonempty, faithful statement supported by the cited quote |
| `segment_ids` | Nonempty array of direct source IDs (takes precedence over any singular `segment_id`) |
| `quote` | Nonempty continuous verbatim text within one cited segment, or several verbatim fragments joined by one `…` located in source order within declared `segment_ids` |
| `evidence_status` | `pending` from extraction; retained items become `verified` programmatically |

Additional fields:

- `decisions`: `status` is `decided` or `superseded`. A superseded decision requires a valid `superseded_by` link to a replacement decision.
- `leadership_requirements`: `status` is `active`.
- `actions`: `status` is `active`; `owner`, `due`, and `dependency` are required strings. Leave each empty unless explicitly supported by cited source text.
- `facts`, `proposals`, `open_questions`, and `uncertainties`: no `status` field.

`uncertainties` uses the same complete item schema as other categories. It records unclear transcription, unresolved references, conflicting values, and uncertain attribution. It is not a shortcut for unsupported final-note claims.

## State matrix

| Category or stage | `status` | Accepted input evidence state | Deterministic result |
| --- | --- | --- | --- |
| Current decision | `decided` | `pending` or `verified` | Retained and marked `verified` if all checks pass |
| Superseded decision | `superseded` plus valid link | `pending` or `verified` | Excluded from synthesis input; broken chains produce anomalies |
| Leadership requirement / action | `active` | `pending` or `verified` | Retained and marked `verified` if all checks pass |
| Fact / proposal / open question / uncertainty | absent | `pending` or `verified` | Retained and marked `verified` if all checks pass |
| Manifest chunk | `pending`, `failed`, or `succeeded` | Not applicable | Separate processing state; never confuse it with evidence state |

Do not manually promote evidence to `verified`. Synthesis consumes only sanitized items returned with `evidence_status="verified"`.

## Classification boundaries

- `facts`: explicit progress, data, background, or statements, including qualifications.
- `decisions`: explicit approvals, agreements, or later adoption.
- `proposals`: suggestions, options, hypotheses, examples, and unadopted positions.
- `leadership_requirements`: requirements or constraints explicitly attributed in the source; do not infer seniority.
- `actions`: explicit future commitments or assignments, not completed work, existing capabilities, routine duties, or generic discussion.
- `open_questions`: unresolved questions or verification needs.
- `uncertainties`: unclear wording, values, references, or attribution.

A suggestion is not a decision, a question is not a deployment, and an example is not an approved parameter.

## Programmatic verification

```python
from meeting_recording_notes import verify_notes

result = verify_notes(merged_evidence, unique_source_segments)
sanitized = result["notes"]
anomalies = result["anomalies"]
```

The verifier checks category containers, item schema, source IDs, quote location, numbers in item text against evidence, explicit states, decision supersession, and action owner/due/dependency support. A `quote` can be a single continuous passage or several verbatim fragments joined by one `…` (fragments must be non-empty with alphanumeric content, located in declared `segment_ids` in source order without overlap, and separated in the same segment by at least one retained character; internal `……` run length is verified verbatim). **Numbers in `text` and action `owner`/`due`/`dependency` are verified only against segments that actually contain matched quote fragments**—unmatched extra `segment_ids` grant no exemption. Unsupported action fields are cleared with anomalies; unsupported items are removed; non-dict or non-string status fields and unknown top-level categories produce schema anomalies rather than exceptions. Every anomaly has a stable content-hash `anomaly_id`.

`validate_independent_review(...)` also enforces reviewer ID independence: `forbidden_reviewer_ids` must be a list, tuple, set, or frozenset of strings (a bare string such as a reviewer name is rejected with `invalid_forbidden_reviewer_ids` and fails closed), and unhashable `disposition` or ID values produce issues rather than `TypeError`. Passing `expected_source_sha256=<source_sha256>` binds the review report to both the candidate hash and the source hash (`report["source_sha256"]`).

Pass deduplicated source segments, not concatenated overlapping chunk views. Duplicate source IDs are invalid input to verification.

These checks are deterministic text and structure checks. They do not establish semantic completeness, correct attribution, appropriate writing, or whether a proposal later became a decision. Independent semantic review remains mandatory.

## Merge and history

1. Deduplicate overlap by exact source identity, not fuzzy similarity.
2. Merge only items describing the same supported matter; retain distinct actors, values, and conditions.
3. Link an explicitly replaced old decision to its replacement rather than deleting history.
4. Append every verification result to a run-local history file. Keep the latest result separately if useful.
5. Maintain an anomaly ledger keyed by `anomaly_id`, including first/last observation, original anomaly, disposition, reason, and repair run.
6. Independent review receives the full historical ledger, not only the latest anomaly list.

Dispositions are `resolved`, `rejected`, or `accepted_deletion`, each with a reason. A clean rerun does not erase an earlier anomaly.
