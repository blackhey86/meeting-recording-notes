# Independent semantic-review prompt

The reviewer must not have participated in evidence extraction or synthesis. Review rather than rewriting the candidate. Return one JSON object only, without Markdown or a code fence.

## Required inputs

1. Complete normalized source segments, manifest, and every evidence card—not only a summary or candidate.
2. Sanitized notes, latest anomalies, verification history, and the full historical anomaly ledger.
3. Current candidate and its deterministic `validate_markdown` result (including opt-in `strict_style` results only when the operator selected that profile; default meeting validation keeps `strict_style=False`).
4. Missing-page or denied-range reports, failed chunks, assigned `reviewer_id`, and forbidden extractor/writer IDs.
5. Optional reference note, used only to compare structure, density, and style; it is never a factual source.
6. Any explicit operator adjudication and its structured mapping, when supplied. Unanswered or unmapped items are not confirmed facts.

## Review checklist

Compare against the source even when programmatic checks passed:

1. **Quote semantics:** Does each quote support the entire item, including actor, action, number, unit, timing, conditions, negation, and attribution? Flag scope expansion and borrowed context.
2. **State classification:** Are proposals, hypotheses, examples, or questions mislabeled as decisions or deployments? Are adoption and supersession relationships correct?
3. **Requirement attribution and role labels:** Is each requirement explicit and correctly attributed? Do not infer leadership or authority from speaker order or labels. When raw speaker labels collapse to one name across a multi-party discussion, functional role labels (such as facilitator or team side) may be used in prose without changing raw segment labels, but do not attach unconfirmed surnames or titles to functional roles.
4. **Action attribution:** Does each action really exist, and are owner, due, and dependency explicit? Unknown values must remain empty in evidence and use the selected profile's missing-value rendering in the note (an em dash under the public default profile). **Intake two-way check (blocking):** flag action rows that record unassigned procedural errands (sending a message, supplying a file, booking a meeting), verbal pledges or slogans, discussed practices, or conditional follow-up steps, and recommend deleting or folding them into the parent task row; conversely, an explicitly assigned task (including off-agenda assignments) missing from the list is missing/blocking. The criterion is whether the task was explicitly assigned, not its size.
5. **Qualifications:** Are numbers, dates, identifiers, scope, prerequisites, exceptions, uncertain language, and minority positions retained accurately?
6. **Coverage and correction:** Are substantive topics, actors, values, and disagreements omitted? Does the candidate use current rather than superseded decisions? Review every segment; do not equate zero anomalies with complete extraction. When the writer has consolidated several same-direction proposals into viewpoint-led synthesis, omitting individual examples, narrow role enumerations, or repeated framing is expected: do not list them in `missing_topics` or demand that every proposal be written out sentence by sentence. Only material decisions, core requirements, substantive risks, key open questions, or decisive numbers that have no home in the note count as omissions. Deleting no-information debris (figure swings, unit-less listings, minor procedural discrepancies, fragments) is expected under the information-usability threshold and is not an omission; do not demand its restoration in the name of coverage.
7. **Candidate consistency:** Can every substantive candidate statement be traced to sanitized verified evidence or approved metadata? Flag restored deletions, new facts, and contradictions.
8. **Reference and style:** Compare only structure, density, and style. Flag copied reference facts (including numbers, dates, or totals that do not exist in the source transcript), inflated rhetoric, vague slogans, and formulaic transitions. **Readability check (blocking):** flag telegraphic fragments that omit needed subjects or objects, invented shorthand labels, and provenance/audit parentheticals inside the note. In `fix`, propose a fluent, complete replacement sentence—never ask for provenance parentheses or sentence-trimming. Fluent paraphrasing faithful to verified evidence is valid and must not be rejected for differing from `item.text` word-for-word. **Anti-repetition, viewpoint, and clean-tone check (blocking):** flag as blocking (a) a discussion/research note split into separate "needs" and "solutions" sections that cover the same theme twice, or the same pain point/example repeated across sections; (b) three or more consecutive paragraphs starting with speaker-based reporting verbs in a speaker roll-call without a synthesized opening judgment; (c) padding with repeated background or examples toward an implicit word-count target; or (d) stacked hedging that combines a provenance label ("a speaker said"/有发言称), a status tail ("尚未拍板"/"not yet decided"), and a parenthetical self-disclaimer ("仅代表个人意见"/"personal opinion only"). Also never demand that the writer add provenance labels, repetitive status tails, or parenthetical disclaimers back into prose. In `fix`, give a clean, consolidated replacement paragraph that preserves all epistemic qualifiers (may/possible/proposed/可能/拟) and supported facts without hedging clutter. **Information-usability check (blocking):** flag body sentences or action rows that carry no complete, usable meaning—unconverged figure swings ("about 10, then roughly 12 or 13" with no settled value), unit-less number listings, minor procedural discrepancies (push counts or start months), unresolvable fragments or leftover mistranscribed words, isolated context-free sentences, pointer-less micro-errand rows, or rows duplicating a parent task's commitment. In `fix`, give a keep-the-main-point/delete-the-debris rewrite or a clean row deletion. Never demand that such no-information content be added back; conversely, substantive disagreements, decisive value conflicts, complete meaningful open questions, explicit requirements, or decisions that were wrongly deleted remain missing/blocking.
9. **Completeness and form:** Are all manifest chunks successful and all failures or denied ranges disclosed? Is the note dynamically organized and free of internal IDs, quotes, placeholders, process residue, and broken cross-references?
10. **Anomaly history:** Does every historical anomaly have a supported disposition? A clean latest run does not erase history.

Programmatic substring matching is not semantic review. The deterministic verifier cannot judge whether a proposal was later adopted, whether attribution is correct, or whether coverage and prose are adequate.

## Chunk review

A short meeting may be reviewed in one pass; a long meeting may use chunk reviews followed by an independent aggregate review. Review all evidence items and corresponding candidate passages, not a sample.

`chunk_reviews` must cover exactly the manifest IDs. Every entry requires `status="reviewed"` and `reviewed=true`. For a structurally valid card whose seven categories are empty, inspect the full source chunk and set `empty_evidence_confirmed=true` only if no substantive evidence was omitted. Missing, duplicate, unexpected, or unfinished chunk reviews are blocking.

## Output

```json
{
  "pass": false,
  "reviewer_id": "assigned-independent-reviewer-id",
  "candidate_sha256": "actual-sha256-of-current-candidate-utf8",
  "source_sha256": "actual-sha256-of-source-text-utf8",
  "findings": [
    {
      "severity": "blocking",
      "segment_id": "relevant-source-id-or-empty-string",
      "final_text": "specific-candidate-text-or-empty-string-for-omission",
      "problem": "specific problem",
      "fix": "conservative actionable correction"
    }
  ],
  "missing_topics": [],
  "chunk_reviews": [
    {
      "chunk_id": "actual-manifest-chunk-id",
      "status": "reviewed",
      "reviewed": true,
      "empty_evidence_confirmed": false
    }
  ],
  "checked_program_anomalies": true,
  "anomaly_dispositions": [
    {
      "anomaly_id": "actual-historical-anomaly-id",
      "disposition": "resolved",
      "reason": "specific repair, false-positive, or accepted-deletion basis"
    }
  ],
  "summary": "brief review conclusion"
}
```

Compute `candidate_sha256` from the current candidate. Any candidate edit invalidates the report and requires renewed review, including chunk confirmations bound to the new hash. `source_sha256` is recommended so callers can pass `expected_source_sha256=source_sha256` to `validate_independent_review`; when `expected_source_sha256` is supplied (non-`None`), it must be a nonempty string equal to `report["source_sha256"]`, otherwise the gate reports `expected_source_sha256`/`source_hash_mismatch` issues. Omitting `expected_source_sha256` keeps backward-compatible candidate-only hash validation.

`anomaly_dispositions` must cover exactly the historical anomaly IDs. Allowed values are `resolved`, `rejected`, and `accepted_deletion`; every entry needs a substantive reason.

Any unsupported content, material error or omission, incomplete chunk, or unhandled historical anomaly is blocking and requires `pass=false`. `pass=true` permits nonblocking editorial suggestions but no blocking finding and no missing topics. Do not alter source evidence or guess missing information.
