# Contributing

1. Keep the core package standard-library only unless a proposal explains why a runtime dependency is necessary.
2. Add regression tests for behavior changes. Run `python -m unittest discover -s tests -v` before submitting.
3. Use only fictional transcripts, names, organizations, amounts, and identifiers in tests and documentation.
4. Preserve fail-closed behavior for malformed or incomplete transcripts and invalid review reports.
5. Keep deterministic validation separate from semantic review: textual matching does not prove that an LLM summary is correct.
6. Do not commit generated run directories, meeting media, credentials, local paths, or real note-vault content.

For design changes, document the affected public API, input contract, validation profile, and migration impact.
