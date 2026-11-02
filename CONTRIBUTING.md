# Contributing

Keep the suite dependency-light. Thread Library is focused on locally saved Claude desktop Code threads. It must remain usable without a Claude login and must not alter source conversations or their lifecycle state.

Use synthetic fixtures for parser and status changes. Build them in temporary directories as the existing tests do; never check in a real session, export, account identifier, or screenshot of someone's history. Avoid adding third-party application code or binaries. See [implementation provenance](lib/cc_threads/PROVENANCE.md) and [SECURITY.md](SECURITY.md).

Run the tests before submitting a change:

```sh
python3 -m unittest discover -s lib/cc_threads -v
node --test lib/cc_threads/test_web.cjs
node --check lib/cc_threads/web/app.js
bash -n bin/cc-tools bin/cc-session bin/cc-remote install.sh
python3 scripts/check-public-history.py
```

Python uses only the standard library. Node.js 18 or newer is needed for the frontend regression tests, not to run the viewer. Changes to supported formats should explain what is preserved, omitted, or unsupported. Keep archive/deletion checks conservative, and test dismissal during an in-flight read or export when changing those paths.

For new features or a substantial UI change, describe the user problem and expected behavior in an issue before expanding the implementation. Discuss changes to credentials, source lifecycle, automatic execution, or persistent history storage before adding them. App launches must remain explicit and must preserve the destination app’s permission settings.
