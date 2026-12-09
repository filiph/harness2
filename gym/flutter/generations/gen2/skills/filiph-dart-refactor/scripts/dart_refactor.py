#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""dart_refactor.py — semantic Dart/Flutter refactoring CLI via the Dart Analysis Server (LSP).

Pure standard library. Run with:  uv run dart_refactor.py <subcommand> ...

All user-facing coordinates are 1-based lines and 1-based columns.
Internal LSP calls use 0-based lines and 0-based UTF-16 character offsets.
"""

import argparse
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

CLIENT_ID = "dart-refactor-cli"
ANALYSIS_TIMEOUT_S = 90
REQUEST_TIMEOUT_S = 180


# ---------------------------------------------------------------------------
# SDK / project helpers
# ---------------------------------------------------------------------------


def _resolve_dart_cmd(cwd):
    """Prefer `fvm dart`, fall back to plain `dart`."""
    for cmd in (["fvm", "dart"], ["dart"]):
        exe = shutil.which(cmd[0])
        if not exe:
            continue
        try:
            proc = subprocess.run(
                cmd + ["--version"],
                cwd=str(cwd),
                capture_output=True,
                text=True,
                timeout=60,
            )
        except (subprocess.TimeoutExpired, OSError):
            continue
        if proc.returncode == 0:
            return cmd
    raise RuntimeError("No working Dart SDK found (tried `fvm dart` and `dart`).")


def _find_project_root(start_path):
    """Walk upwards from `start_path` (file or dir) looking for pubspec.yaml."""
    p = Path(start_path).resolve()
    if p.is_file():
        p = p.parent
    for candidate in [p, *p.parents]:
        if (candidate / "pubspec.yaml").is_file():
            return candidate
    return p  # fall back to the starting directory


def _parse_pubspec_name(project_root):
    """Extract `name: <pkg>` from pubspec.yaml."""
    pubspec = Path(project_root) / "pubspec.yaml"
    if not pubspec.is_file():
        return None
    for line in pubspec.read_text().splitlines():
        m = re.match(r"^name:\s*['\"]?([A-Za-z0-9_]+)['\"]?\s*$", line)
        if m:
            return m.group(1)
    return None


# ---------------------------------------------------------------------------
# Coordinate conversion (1-based user coords <-> 0-based LSP coords)
# ---------------------------------------------------------------------------


def _utf16_len(s):
    return len(s.encode("utf-16-le")) // 2


def user_to_lsp(lines, line1, col1):
    """1-based line/col (code points) -> LSP {line, character} (0-based, UTF-16)."""
    line0 = line1 - 1
    if line0 < 0 or line0 >= len(lines):
        raise ValueError(f"line {line1} out of range (file has {len(lines)} lines)")
    prefix = lines[line0][: max(0, col1 - 1)]
    return {"line": line0, "character": _utf16_len(prefix)}


def lsp_to_user(lines, pos):
    """LSP {line, character} (0-based, UTF-16) -> (1-based line, 1-based col code points)."""
    line0 = pos["line"]
    char = pos.get("character", 0)
    line = lines[line0] if 0 <= line0 < len(lines) else ""
    enc = line.encode("utf-16-le")
    prefix = enc[: char * 2].decode("utf-16-le", errors="ignore")
    return line0 + 1, len(prefix) + 1


def _uri_to_path(uri):
    if uri.startswith("file://"):
        return Path(uri[len("file://") :])
    return Path(uri)


def _path_to_uri(path):
    return Path(path).resolve().as_uri()


def _format_path(path, root=None):
    """Format path relative to cwd or project root when possible."""
    p = Path(path).resolve()
    cwd = Path.cwd().resolve()
    try:
        return str(p.relative_to(cwd))
    except ValueError:
        pass
    if root is not None:
        try:
            return str(p.relative_to(Path(root).resolve()))
        except ValueError:
            pass
    return str(p)


def _word_at(lines, line1, col1):
    """Identifier surrounding a 1-based position."""
    text = lines[line1 - 1] if 0 < line1 <= len(lines) else ""
    col0 = min(max(0, col1 - 1), len(text))
    start = col0
    while start > 0 and (text[start - 1].isalnum() or text[start - 1] == "_"):
        start -= 1
    end = col0
    while end < len(text) and (text[end].isalnum() or text[end] == "_"):
        end += 1
    return text[start:end]


# ---------------------------------------------------------------------------
# LSP client (JSON-RPC over stdio)
# ---------------------------------------------------------------------------


class DartLspClient:
    def __init__(self, dart_cmd, root):
        self.dart_cmd = dart_cmd
        self.root = Path(root).resolve()
        self.root_uri = self.root.as_uri()
        self.proc = None
        self._send_lock = threading.Lock()
        self._queue = queue.Queue()
        self._next_id = 0
        self._reader = None
        self._opened_paths = set()
        self.applied_edits = []  # WorkspaceEdits delivered via workspace/applyEdit

    # -- process / IO -------------------------------------------------------

    def start(self):
        cmd = self.dart_cmd + [
            "language-server",
            "--protocol=lsp",
            f"--client-id={CLIENT_ID}",
        ]
        stderr_target = subprocess.DEVNULL
        if os.environ.get("DART_REFACTOR_DAS_STDERR"):
            stderr_target = open(os.environ["DART_REFACTOR_DAS_STDERR"], "w")
        self.proc = subprocess.Popen(
            cmd,
            cwd=str(self.root),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stderr_target,
        )
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    def _read_loop(self):
        try:
            while True:
                msg = self._read_message()
                if msg is None:
                    self._queue.put(None)
                    return
                self._queue.put(msg)
        except Exception:
            self._queue.put(None)

    def _read_message(self):
        headers = {}
        while True:
            raw = self.proc.stdout.readline()
            if not raw:
                return None
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                break
            key, _, value = line.partition(":")
            headers[key.strip().lower()] = value.strip()
        length = int(headers.get("content-length", "0"))
        body = self.proc.stdout.read(length)
        if not body or len(body) < length:
            return None
        return json.loads(body.decode("utf-8"))

    def _send(self, msg):
        data = json.dumps(msg).encode("utf-8")
        with self._send_lock:
            self.proc.stdin.write(b"Content-Length: %d\r\n\r\n" % len(data))
            self.proc.stdin.write(data)
            self.proc.stdin.flush()

    # -- protocol -----------------------------------------------------------

    def _handle_server_request(self, msg):
        method = msg.get("method", "")
        rid = msg.get("id")
        params = msg.get("params") or {}
        if method == "workspace/configuration":
            result = [None] * len(params.get("items", []))
        elif method == "workspace/workspaceFolders":
            result = [{"uri": self.root_uri, "name": self.root.name}]
        elif method == "workspace/applyEdit":
            # The server asks us (the client) to apply a WorkspaceEdit. We capture
            # it and apply it to disk ourselves, then report success.
            self.applied_edits.append(params.get("edit"))
            result = {"applied": True}
        else:
            result = None
        self._send({"jsonrpc": "2.0", "id": rid, "result": result})

    def _next_request_id(self):
        self._next_id += 1
        return self._next_id

    def request(self, method, params):
        rid = self._next_request_id()
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        deadline_left = REQUEST_TIMEOUT_S
        while True:
            try:
                msg = self._queue.get(timeout=deadline_left)
            except queue.Empty:
                raise RuntimeError(f"Timed out waiting for response to {method}")
            if msg is None:
                raise RuntimeError(f"Analysis server closed while waiting for {method}")
            if msg.get("id") == rid and "method" not in msg:
                if "error" in msg:
                    err = msg["error"]
                    if isinstance(err, dict) and "message" in err:
                        raise RuntimeError(err["message"])
                    raise RuntimeError(str(err))
                return msg.get("result")
            if "method" in msg and "id" in msg:
                self._handle_server_request(msg)
            # notifications are ignored here

    def notify(self, method, params):
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def initialize(self):
        result = self.request(
            "initialize",
            {
                "processId": os.getpid(),
                "clientInfo": {"name": CLIENT_ID, "version": "1.0.0"},
                "rootUri": self.root_uri,
                "workspaceFolders": [{"uri": self.root_uri, "name": self.root.name}],
                "capabilities": {
                    "workspace": {
                        "configuration": True,
                        "applyEdit": True,
                        "executeCommand": {"dynamicRegistration": True},
                        "workspaceEdit": {"documentChanges": True},
                    },
                    "textDocument": {
                        "publishDiagnostics": {},
                        "rename": {"prepareSupport": True},
                        "references": {},
                        "hover": {"contentFormat": ["markdown", "plaintext"]},
                        "definition": {},
                        "codeAction": {
                            "codeActionLiteralSupport": {
                                "codeActionKind": {
                                    "valueSet": [
                                        "refactor",
                                        "refactor.extract",
                                        "refactor.extract.method",
                                        "refactor.extract.widget",
                                    ]
                                }
                            }
                        },
                    },
                },
            },
        )
        self.notify("initialized", {})
        return result

    def did_open(self, path):
        path = Path(path).resolve()
        text = path.read_text()
        uri = path.as_uri()
        self._opened_paths.add(path)
        self.notify(
            "textDocument/didOpen",
            {
                "textDocument": {
                    "uri": uri,
                    "languageId": "dart",
                    "version": 1,
                    "text": text,
                }
            },
        )
        return uri, text

    def wait_for_analysis(self, uri, timeout=ANALYSIS_TIMEOUT_S):
        """Wait until the server publishes diagnostics for `uri` (analysis done)."""
        import time

        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False  # proceed anyway; requests may still work
            try:
                msg = self._queue.get(timeout=remaining)
            except queue.Empty:
                return False
            if msg is None:
                return False
            if "method" in msg and "id" in msg:
                self._handle_server_request(msg)
                continue
            if msg.get("method") == "textDocument/publishDiagnostics":
                diag_uri = msg.get("params", {}).get("uri", "")
                try:
                    diag_path = _uri_to_path(diag_uri).resolve()
                except Exception:
                    diag_path = None
                if diag_path is not None and (
                    diag_path in self._opened_paths or diag_uri == uri
                ):
                    return True
            if msg.get("method") == "$/analyzerStatus":
                # DAS signals global analysis completion via isAnalyzing == false.
                if msg.get("params", {}).get("isAnalyzing") is False:
                    return True

    def close(self):
        try:
            self.request("shutdown", None)
            self.notify("exit", None)
        except Exception:
            pass
        try:
            if self.proc:
                self.proc.wait(timeout=5)
        except Exception:
            try:
                if self.proc:
                    self.proc.kill()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# WorkspaceEdit application
# ---------------------------------------------------------------------------


def _collect_edits(workspace_edit):
    """Normalize a WorkspaceEdit into {uri: [TextEdit, ...]}."""
    changes = {}
    if not workspace_edit:
        return changes
    for uri, edits in (workspace_edit.get("changes") or {}).items():
        changes.setdefault(uri, []).extend(edits or [])
    for dc in workspace_edit.get("documentChanges") or []:
        if "textDocument" in dc:
            changes.setdefault(dc["textDocument"]["uri"], []).extend(
                dc.get("edits") or []
            )
    return changes


def _apply_edits_text(text, edits):
    """Apply LSP TextEdits (0-based, UTF-16) to `text`. Returns new text."""
    lines = text.split("\n")
    offsets = [0]
    for line in lines[:-1]:
        offsets.append(offsets[-1] + len(line) + 1)

    def to_offset(pos):
        line0 = pos["line"]
        ch = pos.get("character", 0)
        if line0 >= len(lines):
            return len(text)
        line = lines[line0]
        enc = line.encode("utf-16-le")
        prefix = enc[: ch * 2].decode("utf-16-le", errors="ignore")
        return offsets[line0] + len(prefix)

    prepared = []
    for e in edits:
        start = to_offset(e["range"]["start"])
        end = to_offset(e["range"]["end"])
        prepared.append((start, end, e.get("newText", "")))
    prepared.sort(key=lambda t: t[0], reverse=True)
    new_text = text
    for start, end, new_text_edit in prepared:
        new_text = new_text[:start] + new_text_edit + new_text[end:]
    return new_text


def _describe_edit(path, text, edit, root=None):
    """1-based description of a single TextEdit against the original `text`."""
    lines = text.split("\n")
    sl, sc = lsp_to_user(lines, edit["range"]["start"])
    el, ec = lsp_to_user(lines, edit["range"]["end"])
    return {
        "path": _format_path(path, root),
        "start_line": sl,
        "start_col": sc,
        "end_line": el,
        "end_col": ec,
        "new_text": edit.get("newText", ""),
    }


def apply_workspace_edit(workspace_edit, dry_run, substitute=None, root=None):
    """Apply (or preview) a WorkspaceEdit on disk. Returns normalized JSON-able dict."""
    files = []
    total_edits = 0
    for uri, edits in _collect_edits(workspace_edit).items():
        path = _uri_to_path(uri)
        text = path.read_text()
        described = [_describe_edit(path, text, e, root=root) for e in edits]
        if substitute is not None:
            for d, e in zip(described, edits):
                e["newText"] = substitute(e.get("newText", ""))
                d["new_text"] = e["newText"]
        if not dry_run:
            new_text = _apply_edits_text(text, edits)
            path.write_text(new_text)
        total_edits += len(edits)
        files.append({"path": _format_path(path, root), "edits": described})
    return {
        "dry_run": dry_run,
        "files_changed": 0 if dry_run else len(files),
        "total_edits": total_edits,
        "files": files,
    }


# ---------------------------------------------------------------------------
# Regex fallbacks
# ---------------------------------------------------------------------------

_SKIP_DIRS = {".dart_tool", ".git", "build", ".fvm"}


def _iter_dart_files(root):
    root = Path(root)
    if root.is_file():
        yield root
        return
    for p in sorted(root.rglob("*.dart")):
        if any(part in _SKIP_DIRS for part in p.parts):
            continue
        yield p


def _match_position(text, start):
    line = text.count("\n", 0, start) + 1
    last_nl = text.rfind("\n", 0, start)
    col = start - last_nl  # last_nl == -1 -> col = start + 1
    return line, col


def regex_rename(old_name, new_name, search_path, dry_run):
    pattern = re.compile(r"\b" + re.escape(old_name) + r"\b")
    files = []
    total = 0
    for f in _iter_dart_files(search_path):
        text = f.read_text()
        matches = list(pattern.finditer(text))
        if not matches:
            continue
        reps = []
        for m in matches:
            line, col = _match_position(text, m.start())
            reps.append(
                {
                    "line": line,
                    "col": col,
                    "old_text": m.group(0),
                    "new_text": new_name,
                }
            )
        total += len(reps)
        if not dry_run:
            f.write_text(pattern.sub(new_name, text))
        files.append({"path": _format_path(f, search_path), "replacements": reps})
    return {
        "mode": "regex",
        "subcommand": "rename",
        "old_name": old_name,
        "new_name": new_name,
        "dry_run": dry_run,
        "files_changed": 0 if dry_run else len(files),
        "total_replacements": total,
        "files": files,
    }


def regex_references(symbol, search_path):
    pattern = re.compile(r"\b" + re.escape(symbol) + r"\b")
    refs = []
    for f in _iter_dart_files(search_path):
        text = f.read_text()
        lines = text.split("\n")
        for m in pattern.finditer(text):
            line, col = _match_position(text, m.start())
            end_col = col + len(m.group(0))
            line_text = lines[line - 1] if line - 1 < len(lines) else ""
            refs.append(
                {
                    "path": _format_path(f, search_path),
                    "line": line,
                    "col": col,
                    "end_line": line,
                    "end_col": end_col,
                    "line_text": line_text,
                }
            )
    refs.sort(key=lambda r: (r["path"], r["line"], r["col"]))
    return {
        "mode": "regex",
        "subcommand": "references",
        "symbol": symbol,
        "count": len(refs),
        "references": refs,
    }


# ---------------------------------------------------------------------------
# CLI position parsing
# ---------------------------------------------------------------------------

_SHORTHAND = re.compile(r"^(.*?):(\d+):(\d+)(?:-(\d+):(\d+))?$")


def parse_shorthand(s):
    m = _SHORTHAND.match(s)
    if not m:
        raise ValueError(
            f"invalid shorthand {s!r}; expected file.dart:line:col "
            "or file.dart:start_line:start_col-end_line:end_col"
        )
    info = {"file": m.group(1)}
    if m.group(4) is not None:
        info.update(
            {
                "start_line": int(m.group(2)),
                "start_col": int(m.group(3)),
                "end_line": int(m.group(4)),
                "end_col": int(m.group(5)),
            }
        )
    else:
        info.update({"line": int(m.group(2)), "col": int(m.group(3))})
    return info


def resolve_position(args, need_range=False):
    info = {}
    target = getattr(args, "target", None)
    if target:
        info.update(parse_shorthand(target))
    for key in (
        "file",
        "line",
        "col",
        "start_line",
        "start_col",
        "end_line",
        "end_col",
    ):
        value = getattr(args, key, None)
        if value is not None:
            info[key] = value
    file = info.get("file")
    if not file:
        raise ValueError(
            "a target is required: shorthand file:line:col or --file/--line/--col"
        )
    if need_range:
        missing = [
            k
            for k in ("start_line", "start_col", "end_line", "end_col")
            if k not in info
        ]
        if missing:
            raise ValueError(f"range required; missing: {', '.join(missing)}")
        return file, (
            info["start_line"],
            info["start_col"],
            info["end_line"],
            info["end_col"],
        )
    if "line" not in info or "col" not in info:
        if "start_line" in info and "start_col" in info:
            info["line"], info["col"] = info["start_line"], info["start_col"]
        else:
            raise ValueError("position required: file:line:col or --line/--col")
    return file, (info["line"], info["col"])


# ---------------------------------------------------------------------------
# Subcommand implementations (LSP mode)
# ---------------------------------------------------------------------------


def _start_client_for(file_path):
    root = _find_project_root(file_path)
    dart_cmd = _resolve_dart_cmd(root)
    client = DartLspClient(dart_cmd, root)
    client.start()
    client.initialize()
    return client, root


def cmd_rename_lsp(file, line, col, new_name, dry_run):
    client, root = _start_client_for(file)
    try:
        path = Path(file).resolve()
        uri, text = client.did_open(path)
        client.wait_for_analysis(uri)
        lines = text.split("\n")
        pos = user_to_lsp(lines, line, col)
        old_name = _word_at(lines, line, col)
        try:
            prep = client.request(
                "textDocument/prepareRename",
                {
                    "textDocument": {"uri": uri},
                    "position": pos,
                },
            )
            if prep is None:
                raise RuntimeError(
                    f"Symbol at {_format_path(path, root)}:{line}:{col} cannot be renamed. "
                    "Cursor must be on a renamable symbol declaration or reference."
                )
            if isinstance(prep, dict) and prep.get("placeholder"):
                old_name = prep["placeholder"]
        except RuntimeError:
            raise
        except Exception:
            pass  # server might not support prepareRename, proceed to rename
        edit = client.request(
            "textDocument/rename",
            {
                "textDocument": {"uri": uri},
                "position": pos,
                "newName": new_name,
            },
        )
        applied = apply_workspace_edit(edit, dry_run, root=root)
        return {
            "mode": "lsp",
            "subcommand": "rename",
            "old_name": old_name,
            "new_name": new_name,
            **applied,
        }
    finally:
        client.close()


def cmd_references_lsp(file, line, col):
    client, root = _start_client_for(file)
    try:
        path = Path(file).resolve()
        uri, text = client.did_open(path)
        client.wait_for_analysis(uri)
        lines = text.split("\n")
        pos = user_to_lsp(lines, line, col)
        symbol = _word_at(lines, line, col)
        result = client.request(
            "textDocument/references",
            {
                "textDocument": {"uri": uri},
                "position": pos,
                "context": {"includeDeclaration": True},
            },
        )
        refs = []
        cache = {}
        for loc in result or []:
            loc_uri = loc["uri"]
            loc_path = _uri_to_path(loc_uri)
            if loc_uri not in cache:
                cache[loc_uri] = loc_path.read_text().split("\n")
            flines = cache[loc_uri]
            sl, sc = lsp_to_user(flines, loc["range"]["start"])
            el, ec = lsp_to_user(flines, loc["range"]["end"])
            line_text = flines[sl - 1] if sl - 1 < len(flines) else ""
            refs.append(
                {
                    "path": _format_path(loc_path, root),
                    "line": sl,
                    "col": sc,
                    "end_line": el,
                    "end_col": ec,
                    "line_text": line_text,
                }
            )
        refs.sort(key=lambda r: (r["path"], r["line"], r["col"]))
        return {
            "mode": "lsp",
            "subcommand": "references",
            "symbol": symbol,
            "count": len(refs),
            "references": refs,
        }
    finally:
        client.close()


def cmd_symbol_info(file, line, col):
    client, root = _start_client_for(file)
    try:
        path = Path(file).resolve()
        uri, text = client.did_open(path)
        client.wait_for_analysis(uri)
        lines = text.split("\n")
        pos = user_to_lsp(lines, line, col)
        symbol = _word_at(lines, line, col)
        hover = client.request(
            "textDocument/hover",
            {
                "textDocument": {"uri": uri},
                "position": pos,
            },
        )
        definition = None
        try:
            defs = client.request(
                "textDocument/definition",
                {
                    "textDocument": {"uri": uri},
                    "position": pos,
                },
            )
        except Exception:
            defs = None
        documentation = None
        type_info = None
        if hover:
            contents = hover.get("contents", {})
            if isinstance(contents, dict):
                documentation = contents.get("value", "")
            elif isinstance(contents, list):
                documentation = "\n".join(
                    c.get("value", "") if isinstance(c, dict) else str(c)
                    for c in contents
                )
            if documentation:
                m = re.search(r"```(?:dart)?\s*\n(.*?)```", documentation, re.DOTALL)
                if m:
                    type_info = m.group(1).strip()
        if defs:
            if isinstance(defs, dict):
                defs = [defs]
            first = defs[0]
            if "targetUri" in first:  # LocationLink
                def_uri, def_range = first["targetUri"], first["targetRange"]
            else:
                def_uri, def_range = first["uri"], first["range"]
            def_path = _uri_to_path(def_uri)
            dlines = def_path.read_text().split("\n")
            dl, dc = lsp_to_user(dlines, def_range["start"])
            del_, dec = lsp_to_user(dlines, def_range["end"])
            definition = {
                "path": _format_path(def_path, root),
                "line": dl,
                "col": dc,
                "end_line": del_,
                "end_col": dec,
            }
        return {
            "mode": "lsp",
            "subcommand": "symbol-info",
            "path": _format_path(path, root),
            "line": line,
            "col": col,
            "symbol": symbol,
            "type": type_info,
            "documentation": documentation,
            "definition": definition,
        }
    finally:
        client.close()


def _extract_via_code_action(
    file, rng, name, kind, placeholder, dry_run, title_hint=None
):
    start_line, start_col, end_line, end_col = rng
    client, root = _start_client_for(file)
    try:
        path = Path(file).resolve()
        uri, text = client.did_open(path)
        client.wait_for_analysis(uri)
        lines = text.split("\n")
        range_param = {
            "start": user_to_lsp(lines, start_line, start_col),
            "end": user_to_lsp(lines, end_line, end_col),
        }
        actions = (
            client.request(
                "textDocument/codeAction",
                {
                    "textDocument": {"uri": uri},
                    "range": range_param,
                    "context": {"diagnostics": []},
                },
            )
            or []
        )

        def matches(a):
            if not isinstance(a, dict):
                return False
            a_kind = (a.get("kind", "") or "").lower()
            a_title = (a.get("title", "") or "").lower()
            if not a_kind.startswith("refactor.extract"):
                return False
            if title_hint:
                hint = title_hint.lower()
                return hint in a_kind or hint in a_title
            return True

        candidates = [a for a in actions if matches(a)]
        action = candidates[0] if candidates else None
        if action is None:
            available = [
                a.get("title")
                for a in actions
                if isinstance(a, dict) and a.get("title")
            ]
            hint_parts = []
            if available:
                hint_parts.append(f"available actions at range: {', '.join(available)}")
            if kind == "extract-method":
                hint_parts.append(
                    "ensure the selection covers a complete expression (e.g. 'a + b') or statement block"
                )
            elif kind == "extract-widget":
                hint_parts.append(
                    "ensure the selection covers a widget expression inside a Flutter build method"
                )
            hint = f" ({'; '.join(hint_parts)})" if hint_parts else ""
            raise RuntimeError(
                f"No '{kind}' refactoring available for the given range{hint}."
            )

        if action.get("edit"):
            workspace_edit = action["edit"]
        elif action.get("command"):
            # Refactorings run via workspace/executeCommand; the server then sends
            # the resulting WorkspaceEdit as a workspace/applyEdit request, which
            # _handle_server_request captures in client.applied_edits.
            client.applied_edits.clear()
            cmd = action["command"]
            client.request(
                "workspace/executeCommand",
                {
                    "command": cmd.get("command"),
                    "arguments": cmd.get("arguments") or [],
                },
            )
            # The WorkspaceEdit may arrive as a workspace/applyEdit request after
            # the executeCommand response, so wait for it explicitly.
            import time

            deadline = time.monotonic() + 30
            while not client.applied_edits:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RuntimeError(f"Server did not return an edit for '{kind}'.")
                try:
                    msg = client._queue.get(timeout=remaining)
                except queue.Empty:
                    continue
                if msg is None:
                    raise RuntimeError(f"Analysis server closed during '{kind}'.")
                if "method" in msg and "id" in msg:
                    client._handle_server_request(msg)
            workspace_edit = {"changes": {}}
            for applied_edit in client.applied_edits:
                for uri_key, edits in _collect_edits(applied_edit).items():
                    workspace_edit["changes"].setdefault(uri_key, []).extend(edits)
        else:
            raise RuntimeError(
                f"Code action for '{kind}' has neither edit nor command."
            )

        # Discover placeholder identifier from the edits if possible, or use default placeholder
        actual_placeholder = placeholder
        for uri_key, edits in workspace_edit.get("changes", {}).items():
            for e in edits:
                nt = e.get("newText", "").strip()
                # If it looks like a function or constructor call: foo(...) or const Foo(...)
                m = re.search(r"\b([a-zA-Z_$][a-zA-Z0-9_$]*)\s*\(", nt)
                if m:
                    actual_placeholder = m.group(1)
                    break
            if actual_placeholder != placeholder:
                break

        def substitute(new_text):
            text = re.sub(r"\b" + re.escape(actual_placeholder) + r"\b", name, new_text)
            if placeholder != actual_placeholder:
                text = re.sub(r"\b" + re.escape(placeholder) + r"\b", name, text)
            return text

        applied = apply_workspace_edit(
            workspace_edit, dry_run, substitute=substitute, root=root
        )
        return {
            "mode": "lsp",
            "subcommand": kind,
            "name": name,
            "file": _format_path(path, root),
            "range": {
                "start_line": start_line,
                "start_col": start_col,
                "end_line": end_line,
                "end_col": end_col,
            },
            "action_title": action.get("title"),
            **applied,
        }
    finally:
        client.close()


def cmd_extract_method(file, rng, name, dry_run):
    return _extract_via_code_action(
        file, rng, name, "extract-method", "newMethod", dry_run, title_hint="method"
    )


def cmd_extract_widget(file, rng, name, dry_run):
    return _extract_via_code_action(
        file,
        rng,
        name,
        "extract-widget",
        "NewWidget",
        dry_run,
        title_hint="widget",
    )


# ---------------------------------------------------------------------------
# extract-to-file (pure file manipulation)
# ---------------------------------------------------------------------------

_IMPORT_RE = re.compile(r"^\s*import\s+['\"][^'\"]+['\"]\s*;\s*$")


def cmd_extract_to_file(source, start_line, end_line, target, symbol, dry_run):
    source = Path(source).resolve()
    target = Path(target).resolve()
    if not source.is_file():
        raise ValueError(f"source file not found: {source}")
    if start_line < 1 or end_line < start_line:
        raise ValueError("invalid line range; lines are 1-based inclusive")
    root = _find_project_root(source)
    pkg = _parse_pubspec_name(root)

    src_lines = source.read_text().split("\n")
    if end_line > len(src_lines):
        raise ValueError(
            f"end_line {end_line} out of range (file has {len(src_lines)} lines)"
        )

    moved = src_lines[start_line - 1 : end_line]
    remaining = src_lines[: start_line - 1] + src_lines[end_line:]

    # Import that `source` needs to reference the moved code in `target`.
    lib_dir = root / "lib"
    try:
        rel = target.resolve().relative_to(lib_dir.resolve())
        if pkg:
            import_stmt = f"import 'package:{pkg}/{rel.as_posix()}';"
        else:
            raise ValueError("no package name in pubspec.yaml")
    except ValueError:
        rel = os.path.relpath(target, source.parent).replace(os.sep, "/")
        if not rel.startswith("."):
            rel = "./" + rel
        import_stmt = f"import '{rel}';"

    # Copy all import statements from source into the top of the target file.
    src_imports = [l.strip() for l in src_lines if _IMPORT_RE.match(l)]

    tgt_exists = target.is_file()
    tgt_lines = target.read_text().split("\n") if tgt_exists else []
    existing_imports = {l.strip() for l in tgt_lines if _IMPORT_RE.match(l)}
    imports_copied = [i for i in src_imports if i not in existing_imports]

    # Insert the target import into the source, after its existing imports.
    import_added = False
    if not any(l.strip() == import_stmt for l in remaining):
        insert_at = 0
        for idx, l in enumerate(remaining):
            if _IMPORT_RE.match(l):
                insert_at = idx + 1
        remaining.insert(insert_at, import_stmt)
        import_added = True

    # Build the new target content: copied imports on top, moved code at the end.
    block = list(moved)
    new_target = imports_copied + tgt_lines
    if new_target and new_target[-1] != "":
        new_target.append("")
    if block:
        new_target.extend(block)

    if not dry_run:
        target.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("\n".join(remaining))
        target.write_text("\n".join(new_target))

    return {
        "mode": "file",
        "subcommand": "extract-to-file",
        "source": _format_path(source, root),
        "target": _format_path(target, root),
        "dry_run": dry_run,
        "moved_lines": {
            "start_line": start_line,
            "end_line": end_line,
            "count": len(moved),
        },
        "symbol": symbol,
        "import_added": import_stmt if import_added else None,
        "imports_copied": imports_copied,
    }


# ---------------------------------------------------------------------------
# Argparse wiring
# ---------------------------------------------------------------------------


def _add_position_args(p):
    p.add_argument(
        "target",
        nargs="?",
        help="shorthand: file.dart:line:col or file.dart:s_line:s_col-e_line:e_col",
    )
    p.add_argument("--file", help="Dart file path")
    p.add_argument("--line", type=int, help="1-based line")
    p.add_argument("--col", type=int, help="1-based column")
    p.add_argument("--start-line", type=int, dest="start_line")
    p.add_argument("--start-col", type=int, dest="start_col")
    p.add_argument("--end-line", type=int, dest="end_line")
    p.add_argument("--end-col", type=int, dest="end_col")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dart_refactor.py",
        description="Semantic Dart refactoring CLI via the Dart Analysis Server (LSP), "
        "with regex fallbacks. All lines/columns are 1-based. Output is JSON.",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p = sub.add_parser("rename", help="Rename a symbol (LSP) or via regex fallback")
    _add_position_args(p)
    p.add_argument("--new-name", help="New name for the symbol")
    p.add_argument("--old-name", help="Regex fallback: symbol to rename")
    p.add_argument("--path", help="Regex fallback: directory to search (default: cwd)")
    p.add_argument(
        "--dry-run", action="store_true", help="Preview only; do not write files"
    )

    p = sub.add_parser("references", help="Find references to a symbol")
    _add_position_args(p)
    p.add_argument("--symbol", help="Regex fallback: symbol to search for")
    p.add_argument("--path", help="Regex fallback: directory to search (default: cwd)")

    p = sub.add_parser("symbol-info", help="Hover/type/definition info for a symbol")
    _add_position_args(p)

    p = sub.add_parser("extract-method", help="Extract a code range into a new method")
    _add_position_args(p)
    p.add_argument("--name", required=True, help="Name of the new method")
    p.add_argument("--dry-run", action="store_true")

    p = sub.add_parser(
        "extract-widget", help="Extract a widget range into a new StatelessWidget"
    )
    _add_position_args(p)
    p.add_argument("--name", required=True, help="Name of the new widget class")
    p.add_argument("--dry-run", action="store_true")

    p = sub.add_parser("extract-to-file", help="Move lines from one file to another")
    p.add_argument("--source", required=True, help="Source Dart file")
    p.add_argument(
        "--start-line", type=int, required=True, help="1-based first line to move"
    )
    p.add_argument(
        "--end-line",
        type=int,
        required=True,
        help="1-based last line to move (inclusive)",
    )
    p.add_argument("--target", required=True, help="Target Dart file")
    p.add_argument(
        "--symbol", help="Optionally wrap moved lines in a function with this name"
    )
    p.add_argument("--dry-run", action="store_true")

    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.subcommand == "rename":
            if args.old_name:
                if not args.new_name:
                    raise ValueError("--new-name is required together with --old-name")
                result = regex_rename(
                    args.old_name, args.new_name, args.path or os.getcwd(), args.dry_run
                )
            else:
                if not args.new_name:
                    raise ValueError("--new-name is required for LSP rename")
                file, (line, col) = resolve_position(args)
                result = cmd_rename_lsp(file, line, col, args.new_name, args.dry_run)
        elif args.subcommand == "references":
            if args.symbol:
                result = regex_references(args.symbol, args.path or os.getcwd())
            else:
                file, (line, col) = resolve_position(args)
                result = cmd_references_lsp(file, line, col)
        elif args.subcommand == "symbol-info":
            file, (line, col) = resolve_position(args)
            result = cmd_symbol_info(file, line, col)
        elif args.subcommand == "extract-method":
            file, rng = resolve_position(args, need_range=True)
            result = cmd_extract_method(file, rng, args.name, args.dry_run)
        elif args.subcommand == "extract-widget":
            file, rng = resolve_position(args, need_range=True)
            result = cmd_extract_widget(file, rng, args.name, args.dry_run)
        elif args.subcommand == "extract-to-file":
            result = cmd_extract_to_file(
                args.source,
                args.start_line,
                args.end_line,
                args.target,
                args.symbol,
                args.dry_run,
            )
        else:  # pragma: no cover
            raise ValueError(f"unknown subcommand: {args.subcommand}")
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
