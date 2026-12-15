# Thread Library

A local, read-only viewer for Claude desktop's saved **Code** threads. No Claude login, subscription, network connection, or Python packages are required. Requires Python 3.10 or later; it uses only the standard library. The web interface has no external scripts, fonts, analytics, or model calls.

Read the history already on your Mac, keep archived and deleted work out of the active list, and take selected conversations to Codex or T3 using a handoff or export.

This is an independent project, not an Anthropic product or a modification of Claude Desktop. See [implementation provenance](PROVENANCE.md).

## Install

Clone the repository or download its source archive, then open the viewer:

```sh
git clone https://github.com/caezium/cc-tools.git
cd cc-tools
./install.sh
cc-threads serve
```

The default storage locations and direct app launches target macOS. The reader and tests can use a copied local dataset on other systems through `--session-root` and `--projects-root`; there is no automatic Windows or Linux desktop discovery.

## Open it

Run `cc-threads` or choose it from `cc-tools`. Keep its Terminal window open while browsing; Control-C stops the viewer. If the browser does not open, use the local URL printed in Terminal. A source checkout can also run `./bin/cc-threads` without installation.

Search titles, folders, and the visible user/assistant conversation text. Results arrive progressively with matching excerpts; changing the query cancels the old search. Search data is cached only in memory while the viewer runs. Archived, deleted, unreadable, and orphaned entries are excluded. Search does not include hidden reasoning, tool output, or injected context.

Filter by project or sort the results. **Find in this conversation** narrows the selected thread to matching messages. **Tools & context** includes saved tool calls, results, and injected context in the reader; the conversation filter also searches those blocks while the toggle is on. Long conversations initially show the latest 60 matching messages. Command-K focuses the main search.

## Review and continue

Choose **Review & continue** to inspect the exact brief. **Your task brief** lets you add your current goal, constraints, decisions you approve, relevant files, and unfinished work. The default includes recorded project metadata and quotations of the first and latest two eligible user messages (up to 1,500 characters each). This is a deterministic selection, not an AI summary; it may omit intervening requirements, so review it before transferring.

Previous assistant replies and marked compaction summaries are excluded by default. The viewer does not infer approved decisions, completed work, changed files, or passing tests from model assertions. The receiving model is asked to inspect current files and reproduce relevant checks. If the historical requests are ambiguous, it should ask for clarification rather than infer approval from a previous model's reply.

**Include historical conversation excerpts** is off each time you open a new preview. Enabling it adds up to 12 recent eligible user/Claude messages as attributed JSON quotations, capped at 4,000 characters per message and 24,000 characters total. Compaction summaries, injected context, hidden reasoning, and tool output remain excluded. The preview token binds this choice to the exact content reviewed; changing the checkbox prepares a new preview.

The brief includes a **status-only** command, which returns an ID and active/unavailable status without reading or printing transcripts. It also includes an on-demand history command: the index lists message IDs and speakers without message text, and a selected ID returns one attributed excerpt. These lookups recheck active status. The receiving model is told to consult history for a specific unresolved question rather than load the full conversation by default. These boundaries reduce automatic exposure to earlier conclusions; they do not guarantee that a model cannot be influenced by quoted history.

This is not a full native session import. A changed conversation requires a refreshed preview; an archived or deleted source cannot be continued through the viewer.

- **Copy handoff** rechecks the preview and copies its contents for you to paste into another conversation.
- **Open draft in T3** opens the installed desktop app through its local `t3code://new` prompt link. The draft points to a private local handoff file. Select **this computer and the correct project** in T3 before pressing Send; a different machine cannot read that file. T3 does not start the agent automatically. A recent T3 Code version with prompt-link support is required.
- **Start Codex in Terminal** opens the installed Codex CLI in the original project folder. It starts an interactive session with the handoff request, using your existing model and permission settings. The launcher rechecks active status and preview freshness immediately before starting Codex.

Direct app launch currently supports macOS. The relevant app must be installed; Codex must be on the viewer's PATH. Launching saves the reviewed Markdown in a new `cc-threads-handoff-*` temporary directory, readable only by your OS user. The path is shown after launch. Keep it until the receiving agent has read it, then delete that directory when you no longer need the snapshot. Launch errors remove the newly prepared files. Successful launches retain them; no background process deletes your handoff while an agent may still need it.

The new agent receives a status-recheck instruction before reading the snapshot. As with any export, the viewer cannot revoke copied context or control an agent after handoff. Claude's data and project files are not changed by the viewer; work performed later by the agent follows that app's permissions.

**Export Markdown** downloads the saved visible conversation and tool history; images are marked. **Export JSON** also preserves locally embedded images. These are portable exports, not native Codex or T3 database imports. Browser downloads normally go to Downloads. Hidden reasoning, API request logs, and desktop settings are omitted; missing transcripts and incomplete records are reported.

Handoffs and exports are not automatically redacted: messages, tool output, paths, and images can contain private information. Review the preview or file before transferring it. See [security and privacy](../../SECURITY.md).

## Thread status

The list starts from current desktop metadata, not the raw transcript directory. A record must explicitly be unarchived, absent from the archive index, and free of matching deletion tombstones. Removed or unreadable records and orphaned transcripts are excluded. This is intentionally conservative when desktop metadata is incomplete.

The viewer refreshes status every 30 seconds while visible and when you return to the window. **Refresh** also reloads an open conversation. Opening or exporting a thread rechecks its current status, including after parsing its transcript; archived or deleted threads cannot be exported. A file already downloaded or text already copied is a snapshot and cannot be recalled if you later archive the source.

It reads these locations:

```
~/Library/Application Support/Claude/claude-code-sessions/
~/.claude/projects/
```

Only locally saved Claude desktop Code sessions are supported. Claude web chats, Cowork, and server-only history are outside this viewer. If several account directories exist on this Mac, active local Code records from each are included. It does not contact Anthropic.

### Redacted copies

If your local copies have had their session IDs removed, keep the matching private index at `~/.config/cc-tools/thread-links.json` across upgrades. The viewer reads this optional file only for the default source folders. It never writes it or guesses links from matching filenames. A fresh installation alone cannot reconstruct missing links.

The index contains local aliases and file fingerprints. Keep it private. The viewer checks the metadata and transcript against the index and still enforces archive and deletion markers. An entry labeled **No linked transcript** has no verified message source. When message links are missing, the viewer shows saved file order and warns that earlier branches may appear.

## Command line

```sh
cc-threads serve
cc-threads serve --no-open
cc-threads list
cc-threads status THREAD_ID
cc-threads history THREAD_ID
cc-threads history THREAD_ID --message-id MESSAGE_ID
cc-threads history THREAD_ID --before MESSAGE_ID
cc-threads export THREAD_ID --format handoff --output brief.md
cc-threads export THREAD_ID --format handoff --include-history --output brief-with-history.md
cc-threads export THREAD_ID --format markdown --output conversation.md
cc-threads export THREAD_ID --format json --output conversation.json
python3 -m unittest discover -s lib/cc_threads -v
node --test lib/cc_threads/test_web.cjs
```

`THREAD_ID` is the viewer ID returned by `list`. For another local backup, put `--session-root PATH --projects-root PATH` before the command. Each server listens only on an automatically assigned loopback port. Its API requires the per-launch key supplied to the opened browser.

`history` returns at most 20 message IDs per page; use the returned `earlier_before` value with `--before` for older IDs. `--message-id` returns at most 4,000 text characters with a `truncated` flag. It is a bounded lookup, not a replacement for explicit full Markdown/JSON exports.

Node.js 18 or newer is needed only for the frontend regression tests. Running the viewer requires Python and a modern browser, with no package installation.

## Limitations

- The local desktop metadata format is undocumented and can change. The viewer excludes records whose active state it cannot verify.
- Conversation conversion is best-effort. It follows the latest recorded message branch and retains linked compacted history when available; missing ancestors are reported.
- Markdown rendering is intentionally limited. Tables, nested lists, and agent-specific attachments may appear as plain text or placeholders.
- A portable JSON export is not a native Codex or T3 session import. A copied handoff references the current machine's files.
- This project does not recover deleted conversations, unlock Claude features, or synchronize with an account. Explicit launch actions open your installed agent apps; the viewer itself makes no model requests.

## License and contributions

Thread Library is available under the [MIT License](LICENSE). The license covers this implementation, not third-party applications or the contents of your transcripts.

For contributions, start with [CONTRIBUTING.md](../../CONTRIBUTING.md). Please use fictional transcripts when reporting format problems.
