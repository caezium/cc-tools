"""Explicit, previewed handoffs to local applications. No model API calls."""
from collections import OrderedDict
import hashlib
import json
from pathlib import Path
import plistlib
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlencode

from handoff import GUIDANCE


class PreviewChanged(ValueError):
    pass


def revision(thread):
    content = {k: v for k, v in thread.items() if k != "checked_at"}
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def with_notes(text, notes):
    return ("## Current task brief (written by the user)\n\n" + notes.strip() + "\n\n" + text) if notes.strip() else text


def launch_prompt(thread, handoff_path, status_command):
    return (
        "Start a new conversation from a user-reviewed task brief on this computer.\n"
        "Before reading the brief or doing any work, run this status-only check:\n" + status_command + "\n"
        "If it fails or does not report active, stop. Do not replace this check with a transcript export.\n"
        "Then read the reviewed brief file: " + json.dumps(str(handoff_path)) + "\n"
        "Recorded project directory (verify before editing): " + json.dumps(thread["cwd"] or "not recorded") + "\n"
        + GUIDANCE
    )


def capabilities():
    mac = sys.platform == "darwin"
    t3 = False
    if mac:
        for root in (Path("/Applications"), Path.home() / "Applications"):
            for app in root.glob("*T3*.app"):
                try:
                    with (app / "Contents/Info.plist").open("rb") as file:
                        info = plistlib.load(file)
                    t3 |= any("t3code" in item.get("CFBundleURLSchemes", []) for item in info.get("CFBundleURLTypes", []))
                except (OSError, ValueError):
                    pass
    return {"codex": bool(mac and shutil.which("codex")), "t3": t3, "mac": mac}


class Handoffs:
    def __init__(self, store, formatter, command, app_path):
        self.store, self.formatter, self.command = store, formatter, command
        self.app_path = Path(app_path)
        self.previews = OrderedDict()
        self.lock = threading.RLock()

    def preview(self, key, include_history=False):
        if type(include_history) is not bool:
            raise ValueError("The history choice must be true or false.")
        thread = self.store.thread(key)
        token = secrets.token_urlsafe(24)
        text = self.formatter(thread, handoff=True, include_history=include_history)
        with self.lock:
            self.previews[token] = (key, revision(thread), text, time.monotonic())
            while len(self.previews) > 16:
                self.previews.popitem(last=False)
        return {"token": token, "text": text, "title": thread["title"], "cwd": thread["cwd"], "include_history": include_history, "capabilities": capabilities()}

    def continue_in(self, key, token, destination, notes):
        if destination not in ("copy", "codex", "t3"):
            raise ValueError("Choose Copy, Codex, or T3.")
        if not isinstance(token, str) or not isinstance(notes, str) or len(notes) > 8000:
            raise ValueError("The request must be text of at most 8,000 characters.")
        notes.encode("utf-8")
        with self.lock:
            saved = self.previews.get(token)
            if not saved or saved[0] != key or time.monotonic() - saved[3] > 900:
                raise PreviewChanged("This preview expired. Refresh it before continuing.")
            thread = self.store.thread(key)
            if revision(thread) != saved[1]:
                raise PreviewChanged("The conversation changed. Refresh the preview to review its latest context.")
            text = with_notes(saved[2], notes)
            if destination == "copy":
                return {"text": text}
            if not capabilities()[destination]:
                raise ValueError("The selected app is unavailable. Copy the handoff, or install the app and refresh the preview.")
            cwd = Path(thread["cwd"]).expanduser()
            if destination == "codex" and (not thread["cwd"] or not cwd.is_absolute() or not cwd.is_dir()):
                raise ValueError("The original project folder is unavailable. Copy the handoff and choose a project in Codex.")
            folder = Path(tempfile.mkdtemp(prefix="cc-threads-handoff-"))
            handoff = folder / "handoff.md"
            try:
                handoff.write_text(text, encoding="utf-8")
                handoff.chmod(0o600)
                prompt = launch_prompt(thread, handoff, self.command(thread))
                if destination == "t3":
                    if len(prompt.encode("utf-16-le")) // 2 > 8000:
                        raise ValueError("The local paths are too long for a T3 prompt link. Use Copy instead.")
                    argv = ["/usr/bin/open", "t3code://new?" + urlencode({"prompt": prompt})]
                else:
                    payload = folder / "launch.json"
                    payload.write_text(json.dumps({"id": key, "revision": saved[1], "roots": thread["source_roots"],
                                                   "cwd": str(cwd), "prompt": prompt, "codex": shutil.which("codex")}), encoding="utf-8")
                    payload.chmod(0o600)
                    script = folder / "Launch Codex.command"
                    script.write_text("#!/bin/sh\nexec " + shlex.join([sys.executable, str(self.app_path.with_name("launch_codex.py")), str(payload)]) + "\n")
                    script.chmod(0o700)
                    argv = ["/usr/bin/open", "-a", "Terminal", str(script)]
                # A user may archive the source while the handoff is being prepared.
                if revision(self.store.thread(key)) != saved[1]:
                    raise PreviewChanged("The conversation changed. Refresh the preview before continuing.")
                subprocess.run(argv, check=True, capture_output=True, timeout=15)
            except Exception:
                shutil.rmtree(folder)
                raise
            del self.previews[token]
            return {"destination": destination, "handoff_path": str(handoff)}


def run_codex(payload_path, store_factory):
    """Recheck again inside Terminal, immediately before starting the CLI."""
    payload = json.loads(Path(payload_path).read_text(encoding="utf-8"))
    store = store_factory(payload["roots"]["sessions"], payload["roots"]["projects"])
    if revision(store.thread(payload["id"])) != payload["revision"]:
        raise PreviewChanged("The conversation changed after launch. Return to Thread Library for a fresh preview.")
    return subprocess.call([payload["codex"], "--cd", payload["cwd"], "--", payload["prompt"]])
