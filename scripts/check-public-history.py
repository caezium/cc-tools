#!/usr/bin/env python3
"""Reject local data, personal home paths, and real tailnet addresses in Git history."""
import ipaddress
from pathlib import PurePosixPath
import re
import subprocess
import sys


def check(repo="."):
    def git(*args):
        return subprocess.check_output(["git", "-C", repo, *args])

    findings = []
    network = ipaddress.ip_network("100.64.0.0/10")
    examples = {"100.64.0.0", "100.64.0.10", "100.100.100.100"}
    for line in git("rev-list", "--objects", "--all").decode().splitlines():
        oid, _, path = line.partition(" ")
        kind = git("cat-file", "-t", oid).decode().strip()
        if kind not in ("blob", "commit", "tag"):
            continue
        data = git("cat-file", kind, oid).decode("utf-8", errors="replace")
        reasons = []
        for address in re.findall(r"\b100\.(?:\d{1,3}\.){2}\d{1,3}\b", data):
            try:
                if ipaddress.ip_address(address) in network and address not in examples:
                    reasons.append("non-example tailnet address")
            except ValueError:
                pass
        if re.search(r"/Users/(?!example(?:/|\b))[A-Za-z0-9_.-]+", data):
            reasons.append("personal home path")
        if path and (PurePosixPath(path).suffix in {".jsonl", ".sqlite", ".db", ".pem", ".key", ".asar"}
                     or PurePosixPath(path).name == "thread-links.json" or ".claude/" in path):
            reasons.append("local data or private artifact")
        for reason in sorted(set(reasons)):
            findings.append(f"{oid[:12]} {path or kind}: {reason}")
    for finding in findings:
        print(finding, file=sys.stderr)
    if not findings:
        print("Public history check passed: no personal paths, real tailnet addresses, or local data artifacts found.")
    return bool(findings)


if __name__ == "__main__":
    raise SystemExit(check(sys.argv[1] if len(sys.argv) > 1 else "."))
