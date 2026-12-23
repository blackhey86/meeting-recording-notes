# Evidence-extraction prompt

Provide this prompt and the complete `segments` of exactly one chunk to the extraction task. Return one JSON object only, with no Markdown, commentary, or code fence.

## Task

Extract only statements directly supported by the supplied transcript. Separate facts, explicit decisions, proposals, explicitly attributed requirements, concrete future actions, open questions, and uncertainties. Every item must include locatable verbatim evidence.

## Input

- `chunk_id`: current chunk identifier.
- `segments`: ordered objects containing `segment_id`, `speaker`, and `text`, with optional timing and fragment offsets.

The first segment may be overlap from the previous chunk. Use it for context, but do not assume knowledge of other chunks or earlier extraction results. The orchestrator deduplicates overlap by exact source identity.

## Output card

```json
{
  "chunk_id": "chunk-0001",
  "topic": "Actual topic or empty string",
  "unit_or_speaker": "Explicit unit or speaker, or a functional role label when speaker labels collapse, otherwise empty string",
  "facts": [],
  "decisions": [],
  "proposals": [],
  "leadership_requirements": [],
  "actions": [],
  "open_questions": [],
  "uncertainties": []
}
```

Every non-action item uses:

```json
{
  "id": "stable-unique-item-id",
  "text": "Faithful, specific statement",
  "segment_ids": ["direct-source-id"],
  "quote": "Continuous text from one cited segment, or verbatim fragments joined by one …",
  "evidence_status": "pending"
}
```

Decisions add `"status": "decided"`; a decision explicitly replaced by a later decision instead uses `"status": "superseded"` and a valid `superseded_by` item ID. Leadership requirements add `"status": "active"`. Facts, proposals, open questions, and uncertainties have no `status` field.

Each action uses:

```json
{
  "id": "stable-unique-action-id",
  "text": "Concrete future action",
  "owner": "Explicit owner or empty string",
  "due": "Explicit time expression or empty string",
  "dependency": "Explicit dependency or empty string",
  "segment_ids": ["direct-source-id"],
  "quote": "Continuous text from one cited segment, or verbatim fragments joined by one …",
  "evidence_status": "pending",
  "status": "active"
}
```

All seven arrays are required even when empty. A complete card with empty arrays means no items were extracted; `{}` is invalid. Uncertainties use the same full item schema and a valid quote.

## Rules

1. **Support the whole item.** By default use continuous verbatim text inside one cited segment. When summarizing a dispersed point, you may join several verbatim fragments with a **single `…`** (one ellipsis character): each fragment must be nonempty (containing letters or digits), appear inside one declared `segment_ids` segment, and be located in source order without overlap (adjacent fragments in the same segment must be separated by at least one non-punctuation character after normalization). Use `…` only at join boundaries; internal `……` runs must keep their exact original length. Do not paraphrase inside `quote`. Numbers in `text` and action `owner`/`due`/`dependency` are verified **only against the segments actually matched by the quote**—adding unrelated `segment_ids` cannot lend numbers or names. Every other actor, action, condition, negation, and attribution must also be supported. Narrow or split the item if support is partial.
2. **Preserve raw speaker fields; use role labels in attribution when speaker labels collapse.** Keep raw speaker labels literal in `speaker` and never fabricate `owner`, `due`, `dependency`, identity, or seniority from turn order, titles, or common sense. However, for `unit_or_speaker` and for attribution wording inside `text`, when raw speaker labels are missing, identical across clearly different speakers (for example a shared device or recorder label), or inconsistent with the dialogue, you may write a concise functional role label (such as `facilitator`, `operations side`, or `vendor side`) supported by the dialogue—without attaching unconfirmed surnames or personal titles. User-confirmed role mappings supplied in metadata take precedence.
3. **Separate proposals from decisions.** Suggestions, options, hypotheses, examples, and questions are not approvals. Use `decisions` only for explicit agreement, approval, or later adoption.
4. **Separate requirements from actions.** Use `leadership_requirements` only for explicitly attributed requirements or constraints. Use `actions` for explicit future commitments or assignments; completed work, current capabilities, routine duties, and general status belong in `facts`.
5. **Preserve qualifications.** Keep numbers, dates, units, document identifiers, scope, prerequisites, exceptions, negation, uncertainty, disagreement, and example status. Do not turn “proposed,” “approximately,” or “if” into settled fact.
6. **Do not import context.** Use no external facts or other chunks. Record unresolved references and conflicting source values in `uncertainties` rather than choosing a convenient value.
7. **Handle correction explicitly.** Do not mark a decision superseded merely because a correction keyword appears. Require an actual replacement relationship and a valid linked item.
8. **Prefer omission to fabrication.** Use an empty array when a category has no supported items. Do not promote an unsupported candidate into a formal category.
9. **Audit coverage before returning.** Review every segment, including numeric and conditional statements. Distinguish procedural speech from substantive omissions. An empty card must reflect an actual full-chunk review.
10. **Return valid JSON.** IDs must be nonempty and unique, cited IDs must exist in the input, and quotes must be nonempty.

Prioritize explicit rulings and agreed options, material resource/budget or cross-team coordination, and explicitly assigned side tasks, not only headline topics. When parallel extractors produce cards for different chunks, item `id` values may collide across chunks: the orchestrator must assign a chunk prefix (and update `superseded_by` links) so `id` values are globally unique before merging, then deduplicate by `(category, text, segment_ids, quote)`. Pass `locate_quote(..., allow_multi_fragment=True)` when diagnosing multi-fragment quotes interactively (default `False` keeps single-segment lookup). The orchestrator must run `validate_evidence_card(card, chunk_id)` and then `verify_notes`; neither step may be replaced by this prompt.
