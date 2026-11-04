import json
from pathlib import Path
import shlex
import shutil
import stat
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

import test_app as fixtures
from app import APP_DIR, Store, Unavailable, export_markdown, make_server, recheck_command
from continuation import Handoffs, PreviewChanged, run_codex, with_notes


class ContinuationTests(unittest.TestCase):
    setUp = fixtures.ViewerTests.setUp
    tearDown = fixtures.ViewerTests.tearDown
    session = fixtures.ViewerTests.session
    transcript = fixtures.ViewerTests.transcript
    message = fixtures.ViewerTests.message

    def prepare(self):
        self.session(cwd=str(self.root))
        self.transcript()
        key = self.store.listing()["threads"][0]["id"]
        service = Handoffs(self.store, export_markdown, recheck_command, APP_DIR / "app.py")
        return key, service, service.preview(key)

    def test_content_search_finds_text_and_excludes_archived_and_injected_context(self):
        self.session("project-one")
        self.transcript("project-one", [self.message("u", None, "user", "A copper telescope needs fixing.")])
        self.session("archived", isArchived=True)
        self.transcript("archived", [self.message("u", None, "user", "copper")])
        self.session("context")
        context = self.message("u", None, "user", "copper hidden context")
        context["isMeta"] = True
        self.transcript("context", [context])
        events = list(self.store.search("copper"))
        found = [e["thread"] for e in events if e.get("thread")]
        self.assertEqual([r["title"] for r in found], ["project-one"])
        self.assertIn("copper telescope", found[0]["match"]["snippet"])
        self.assertEqual(found[0]["match"]["count"], 1)
        self.assertTrue(events[-1]["done"])

    def test_search_updates_cached_transcript_and_honors_project_filter(self):
        self.session()
        self.transcript()
        self.assertTrue(any(e.get("thread") for e in self.store.search("parser")))
        self.transcript(records=[self.message("u", None, "user", "A different conversation")])
        self.assertFalse(any(e.get("thread") for e in self.store.search("parser")))
        self.assertFalse(any(e.get("thread") for e in self.store.search("different", "/other/project")))

    def test_search_removes_a_match_archived_during_the_stream(self):
        self.session()
        self.transcript()
        stream = self.store.search("parser")
        next(stream)
        self.assertIsNotNone(next(stream)["thread"])
        self.session(isArchived=True)
        self.assertEqual(list(stream)[-1]["active_ids"], [])

    def test_copy_is_exactly_the_preview_with_the_users_request(self):
        key, service, preview = self.prepare()
        result = service.continue_in(key, preview["token"], "copy", "  Run the parser tests.  ")
        self.assertEqual(result["text"], with_notes(preview["text"], "Run the parser tests."))

    def test_changed_and_archived_sources_cannot_use_an_old_preview(self):
        key, service, preview = self.prepare()
        self.transcript(records=[self.message("new", None, "user", "New request")])
        with self.assertRaises(PreviewChanged):
            service.continue_in(key, preview["token"], "copy", "")
        self.session(isArchived=True)
        with self.assertRaises(Unavailable):
            service.continue_in(key, preview["token"], "copy", "")

    def test_preview_tokens_are_bound_to_the_selected_thread(self):
        key, service, preview = self.prepare()
        self.session("other")
        other = next(r["id"] for r in self.store.listing()["threads"] if r["id"] != key)
        with self.assertRaises(PreviewChanged):
            service.continue_in(other, preview["token"], "copy", "")

    def test_t3_uses_a_local_draft_link_and_private_reviewed_file(self):
        key, service, preview = self.prepare()
        with patch("continuation.capabilities", return_value={"codex": True, "t3": True}), patch("continuation.subprocess.run") as launch:
            result = service.continue_in(key, preview["token"], "t3", "Review before changing code.")
        handoff = Path(result["handoff_path"])
        self.addCleanup(shutil.rmtree, handoff.parent)
        self.assertEqual(handoff.read_text(), with_notes(preview["text"], "Review before changing code."))
        self.assertEqual(stat.S_IMODE(handoff.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(handoff.parent.stat().st_mode), 0o700)
        args = launch.call_args.args[0]
        self.assertEqual(args[0], "/usr/bin/open")
        link = urlsplit(args[1])
        self.assertEqual((link.scheme, link.netloc), ("t3code", "new"))
        prompt = parse_qs(link.query)["prompt"][0]
        self.assertIn(str(handoff), prompt)
        self.assertIn(recheck_command(self.store.thread(key)), prompt)
        self.assertNotIn("Fix the parser", prompt)
        self.assertIn("status-only check", prompt)
        self.assertIn("not your own past reasoning or memory", prompt)
        self.assertNotIn("--format markdown", prompt)
        with self.assertRaises(PreviewChanged):
            service.continue_in(key, preview["token"], "t3", "")

    def test_codex_terminal_launch_rechecks_status_without_permission_overrides(self):
        key, service, preview = self.prepare()
        with patch("continuation.capabilities", return_value={"codex": True, "t3": True}), patch("continuation.shutil.which", return_value="/example/bin/codex"), patch("continuation.subprocess.run") as launch:
            result = service.continue_in(key, preview["token"], "codex", "")
        folder = Path(result["handoff_path"]).parent
        self.addCleanup(shutil.rmtree, folder)
        args = launch.call_args.args[0]
        self.assertEqual(args[:3], ["/usr/bin/open", "-a", "Terminal"])
        script_args = shlex.split(Path(args[3]).read_text().splitlines()[1].removeprefix("exec "))
        self.assertEqual(script_args[:2], [sys.executable, str(APP_DIR / "launch_codex.py")])
        payload = Path(script_args[-1])
        with patch("continuation.subprocess.call", return_value=0) as codex:
            self.assertEqual(run_codex(payload, Store), 0)
        self.assertEqual(codex.call_args.args[0][:4], ["/example/bin/codex", "--cd", str(self.root), "--"])
        self.session(isArchived=True)
        with patch("continuation.subprocess.call") as codex:
            with self.assertRaises(Unavailable): run_codex(payload, Store)
            codex.assert_not_called()

    def test_failed_app_launch_removes_prepared_private_files(self):
        key, service, preview = self.prepare()
        folder = self.root / "failed-handoff"
        folder.mkdir()
        with patch("continuation.capabilities", return_value={"t3": True}), patch("continuation.tempfile.mkdtemp", return_value=str(folder)), patch("continuation.subprocess.run", side_effect=OSError("No app")):
            with self.assertRaises(OSError): service.continue_in(key, preview["token"], "t3", "")
        self.assertFalse(folder.exists())

    def test_archive_during_handoff_preparation_prevents_launch(self):
        key, service, preview = self.prepare()
        original = Path.write_text
        def write(path, *args, **kwargs):
            result = original(path, *args, **kwargs)
            if path.name == "handoff.md": self.session(isArchived=True)
            return result
        with patch("continuation.capabilities", return_value={"t3": True}), patch("pathlib.Path.write_text", new=write), patch("continuation.subprocess.run") as launch:
            with self.assertRaises(Unavailable): service.continue_in(key, preview["token"], "t3", "")
            launch.assert_not_called()

    def test_http_search_preview_and_post_authentication(self):
        key, _, _ = self.prepare()
        server = make_server(self.store)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        base = f"http://127.0.0.1:{server.server_port}"
        headers = {"X-Viewer-Key": server.viewer_key}
        def post(data, extra=None):
            return urlopen(Request(base + f"/api/thread/{key}/continue", data=json.dumps(data).encode(), headers={**headers, **(extra or {})}), timeout=5)
        try:
            with urlopen(Request(base + "/api/search?q=parser", headers=headers), timeout=5) as response:
                events = [json.loads(line) for line in response]
            self.assertEqual(events[-1]["active_ids"], [key])
            with urlopen(Request(base + f"/api/thread/{key}/handoff", headers=headers), timeout=5) as response: preview = json.load(response)
            self.assertFalse(preview["include_history"])
            self.assertNotIn("The parser now handles empty input.", preview["text"])
            with urlopen(Request(base + f"/api/thread/{key}/handoff?include_history=1", headers=headers), timeout=5) as response: with_history = json.load(response)
            self.assertTrue(with_history["include_history"])
            self.assertIn("The parser now handles empty input.", with_history["text"])
            with self.assertRaises(HTTPError) as invalid:
                urlopen(Request(base + f"/api/thread/{key}/handoff?include_history=yes", headers=headers), timeout=5)
            self.assertEqual(invalid.exception.code, 400)
            invalid.exception.close()
            # The POST cannot turn a brief-only token into a history handoff.
            data = {"token": preview["token"], "destination": "copy", "notes": "", "include_history": True}
            for extra in ({"Origin": "https://untrusted.example"}, {"X-Viewer-Key": "wrong"}):
                with self.assertRaises(HTTPError) as error: post(data, extra)
                self.assertEqual(error.exception.code, 403)
                error.exception.close()
            with post(data) as response: self.assertEqual(json.load(response)["text"], preview["text"])
            self.transcript(records=[self.message("new", None, "user", "Changed")])
            with self.assertRaises(HTTPError) as error: post(data)
            self.assertEqual(error.exception.code, 409)
            error.exception.close()
            self.session(isArchived=True)
            with self.assertRaises(HTTPError) as error: post(data)
            self.assertEqual(error.exception.code, 410)
            error.exception.close()
        finally:
            server.shutdown(); server.server_close(); worker.join()

    def test_symlink_install_includes_viewer_assets_and_suite_alias(self):
        repo = APP_DIR.parents[1]
        prefix = self.root / "bin"
        import os
        env = {**os.environ, "PREFIX": str(prefix), "PATH": str(prefix) + os.pathsep + os.environ["PATH"]}
        subprocess.run(["bash", str(repo / "install.sh")], env=env, check=True, capture_output=True, timeout=10)
        result = subprocess.run([str(prefix / "cc-tools"), "threads", "--help"], env=env, capture_output=True, text=True, check=True, timeout=10)
        self.assertIn("cc-threads", result.stdout)
        self.assertTrue((APP_DIR / "web/index.html").is_file())

    def test_homebrew_libexec_layout_resolves_modules_and_assets(self):
        repo = APP_DIR.parents[1]
        libexec = self.root / "libexec"
        shutil.copytree(repo / "bin", libexec / "bin")
        shutil.copytree(repo / "lib", libexec / "lib", ignore=shutil.ignore_patterns("__pycache__"))
        prefix = self.root / "bin"
        prefix.mkdir()
        launcher = prefix / "cc-threads"
        launcher.symlink_to(libexec / "bin/cc-threads")
        result = subprocess.run([str(launcher), "--session-root", str(self.sessions), "--projects-root", str(self.projects), "list"], capture_output=True, text=True, check=True, timeout=10)
        self.assertEqual(json.loads(result.stdout)["threads"], [])
        self.assertTrue((libexec / "lib/cc_threads/web/app.js").is_file())


if __name__ == "__main__":
    unittest.main()
