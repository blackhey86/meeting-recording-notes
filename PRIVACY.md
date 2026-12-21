# Privacy and Data Handling

Meeting transcripts, speaker labels, quotes, evidence cards, candidate notes, user adjudications, and review histories can contain sensitive personal or organizational information.

- The core library has no network dependency and does not transmit meeting content.
- Choose an explicit local output directory outside the source repository for generated run artifacts.
- Keep recording URLs, access tokens, cookies, and account identifiers out of logs and examples. Signed URL query parameters should be redacted before sharing diagnostics.
- Apply your organization's retention policy to transcripts and generated evidence. Delete run directories securely when they are no longer needed.
- Tests and bug reports must use fictional data. Do not paste real meeting excerpts into public issues or pull requests.
- Optional ASR, Tencent Meeting, LLM, browser, and note-vault adapters are not bundled with credentials and do not inherit any local login session.

The `.gitignore` blocks common generated artifacts and media files, but it is not a substitute for reviewing the final diff before publishing.
