# Security and privacy

The sections below describe Thread Library (`cc-threads`). The other suite commands have their own effects: `cc-remote` uses SSH, `cc-session` runs Claude in tmux, and `ccron` changes local scheduler files with backups.

## Local access

The server binds to `127.0.0.1` on an automatically selected port. The data API requires a random per-launch key, and the server validates the HTTP Host header. The launch key is passed to the browser in the URL fragment, removed from the address bar, and retained in that tab's session storage. Do not share the launch URL.

The viewer itself makes no model requests and has no telemetry, remote fonts, external scripts, or background uploads. External links only open when clicked. Transcript content is rendered using DOM text nodes; embedded HTML is not executed. Only locally embedded raster images are displayed.

This is a single-user local utility, not a service for deployment on a shared or public server. Its key is not a security boundary against software running as the same OS user or an untrusted browser extension.

## Source files and exports

Claude's source data is read-only. CLI exports refuse destinations inside the configured session and transcript roots. Metadata records that are unreadable, unsupported, or larger than 2 MiB are excluded. Archive/deletion checks run when opening and exporting, including after reading the transcript.

Exports are **not automatically redacted**. Visible messages, tool inputs and outputs, local paths, and images can contain credentials or personal information. Review an export before sharing it. The viewer omits hidden reasoning, API request logs, and desktop configuration; that is not a guarantee that the remaining conversation is safe to publish.

Historical transcript instructions and tool commands are reference material, not instructions to execute. A copied handoff or downloaded file is a snapshot: it cannot be recalled after a later archive or deletion. Source formats may change, so report mismatches using synthetic examples.

## Reporting a problem

Use GitHub's private vulnerability reporting for this repository when available. Do not attach raw transcripts, launch keys, account settings, or private screenshots to a public issue. A short explanation and a minimal fictional reproducer are usually enough to investigate a bug.

## Handoff previews and app launches

A preview token expires after 15 minutes, with at most 16 previews retained in memory. Copying and launching require the per-launch API key and a token bound to the selected thread. The server rechecks active status and verifies that the conversation still matches the preview. POST requests also reject a foreign Origin.

The default handoff includes a small selection of historical user requests and any current brief the user writes. Prior assistant replies, marked compaction summaries (including those stored with a user role), injected context, hidden reasoning, and tool output are excluded. Enabling historical excerpts produces a new preview token; the transfer request cannot add history to a brief-only token. Historical text is serialized into attributed JSON quotations, with Markdown fences sized to enclose embedded backticks. The viewer does not certify that historical requests remain current or that quoted claims are true.

The status recheck prints only an ID and status, never conversation text. On-demand history lookups return a content-free index or one bounded excerpt, with active-status checks on every lookup. Both the handoff and launch prompt ask the receiving model to establish project state independently and treat past model output as external, unverified evidence. This controls what the viewer supplies automatically; it cannot guarantee how a receiving model will reason, prevent that model from reading other accessible files, or revoke exports already copied.

App launches write the reviewed handoff into an OS temporary directory with mode 0700; the files use mode 0600. These snapshots can contain private content and remain after successful launch so the receiving app can read them. Delete the displayed temporary directory after use. Failed launches remove it.

T3 receives a local draft link pointing to the handoff file, not a web-hosted copy of the conversation. Codex starts in Terminal through a generated launcher that rechecks the source again before invoking the CLI. Neither path overrides model, sandbox, or approval settings. Only fixed application launch commands are used; transcript content is never executed by the viewer. The receiving app may make model requests after the user starts it.

## Public repository checks

CI scans all reachable Git history for credentials and rejects personal home paths, non-example tailnet addresses, and local session artifacts. Use fictional examples and synthetic tests. If you have a cc-tools checkout from before the November 2026 history cleanup, clone the repository afresh before contributing; merging the old history can reintroduce removed data.
