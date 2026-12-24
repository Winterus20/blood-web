#!/usr/bin/env python
"""Differential harness: Python web.py oracle and Blood CLI vs goldens.

Runs the Blood CLI binary and/or the Python oracle with identical arguments,
sanitized environment and deterministic localhost fixtures, then compares exit
code, stdout/stderr, request logs and collected output files against recorded
goldens.

Modes:
  --golden-only   compare the Blood binary directly to recorded goldens
                  (stdlib-only; no Python oracle or reference copy needed)
  --python-only   self-test the Python side against recorded goldens
                  (records goldens when missing)
  --record        (re)record Python stdout/stderr/exit, request log and
                  collected output files under harness/golden/
  --check         compare Python vs goldens and Blood vs Python
  --list          list case names
  --case NAME     select one or more case names/globs (may repeat)
  --all           run all cases
  --blood-bin P   Blood CLI binary (or env BLOODWEB_BIN); relative paths
                  resolve against the invocation directory
  --oracle PATH   Python web.py oracle (or env WEBPY_REFERENCE;
                  fallback: reference/web.py if present); relative paths
                  resolve against the invocation directory

Stdlib-only; offline (except the localhost fixture server).
"""

import argparse
import base64
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DEFAULT_ORACLE = os.path.join(REPO, "reference", "web.py")
GOLDEN_DIR = os.path.join(HERE, "golden")

BASE_PLACEHOLDER = "http://127.0.0.1:PORT"

# Environment variables that must not leak into oracle runs.
_REMOVE_ENV = {
    "BRAVE_API_KEY",
    "BRAVE_SEARCH_API_KEY",
    "SERPER_API_KEY",
    "EXA_API_KEY",
    "TAVILY_API_KEY",
    "QUERIT_API_KEY",
    "LINKUP_API_KEY",
    "FIRECRAWL_API_KEY",
    "SEARXNG_URL",
    "WEBPY_API_ORDER",
    "WEBPY_ALLOW_PRIVATE",
    "WEBPY_MAX_MB",
    "WEBPY_CACHE_MAX_MB",
    "WEBPY_HTTP_TIMEOUT",
    "WEBPY_CFFI_TIMEOUT",
    "WEBPY_API_TIMEOUT",
    "WEBPY_REMOTE_TIMEOUT",
    "WEBPY_FIRECRAWL_MAX_AGE_MS",
    "WEBPY_FIRECRAWL_CATEGORIES",
    "WEBPY_TAVILY_EXTRACT_DEPTH",
    "WEBPY_REFERENCE",
    "BLOODWEB_CACHE_DIR",
}

ALLOW_PRIVATE = {"WEBPY_ALLOW_PRIVATE": "1"}

# Volatile / environment-dependent JSON keys.
VOLATILE_MASK_KEYS = {"ms"}
AGE_KEYS = {"oldest_age_s", "newest_age_s", "cooldown_s", "last_ok_age_s"}


def clean_env(extra=None):
    env = dict(os.environ)
    for k in _REMOVE_ENV:
        env.pop(k, None)
    if extra:
        env.update(extra)
    return env


class Step:
    __slots__ = (
        "args",
        "env",
        "expect_exit",
        "expect_stdout_contains",
        "expect_stderr_contains",
        "expire_cache_after",
        "control_after",
        "collect_files",
    )

    def __init__(
        self,
        args,
        env=None,
        expect_exit=None,
        expect_stdout_contains=None,
        expect_stderr_contains=None,
        expire_cache_after=False,
        control_after=None,
        collect_files=None,
    ):
        self.args = args
        self.env = env or {}
        self.expect_exit = expect_exit
        self.expect_stdout_contains = expect_stdout_contains or []
        self.expect_stderr_contains = expect_stderr_contains or []
        self.expire_cache_after = expire_cache_after
        self.control_after = control_after
        self.collect_files = collect_files or []


class Case:
    __slots__ = (
        "name",
        "steps",
        "needs_server",
        "robots_mode",
        "compare_exit_only",
        "skip_for_blood",
    )

    def __init__(
        self,
        name,
        args=None,
        steps=None,
        env=None,
        needs_server=False,
        robots_mode="allow",
        expect_exit=None,
        expect_stdout_contains=None,
        expect_stderr_contains=None,
        expire_cache_after=False,
        control_after=None,
        collect_files=None,
        compare_exit_only=False,
        skip_for_blood=False,
    ):
        self.name = name
        if steps is None:
            steps = [Step(
                args or [],
                env=env,
                expect_exit=expect_exit,
                expect_stdout_contains=expect_stdout_contains,
                expect_stderr_contains=expect_stderr_contains,
                expire_cache_after=expire_cache_after,
                control_after=control_after,
                collect_files=collect_files,
            )]
        self.steps = steps
        self.needs_server = needs_server
        self.robots_mode = robots_mode
        self.compare_exit_only = compare_exit_only
        self.skip_for_blood = skip_for_blood


def build_cases():
    cases = []

    # ----- offline CLI ----------------------------------------------------
    cases.append(Case("doctor_json", ["doctor", "--json"], expect_exit=0))
    cases.append(Case("doctor_text", ["doctor"], expect_exit=0))
    cases.append(Case("cache_stats_json", ["cache", "stats", "--json"], expect_exit=0))
    cases.append(Case("cache_clear_json", ["cache", "clear", "--json"], expect_exit=0))
    cases.append(Case(
        "cache_clear_expired_json",
        ["cache", "clear", "search", "--expired", "--json"],
        expect_exit=0,
    ))
    cases.append(Case(
        "search_explicit_engine_no_key",
        ["search", "python", "--engine", "brave", "-n", "3"],
        expect_exit=2,
        expect_stdout_contains=["[]"],
        expect_stderr_contains=["sonuc yok"],
    ))
    cases.append(Case("unknown_flag", ["--unknown"], expect_exit=2, compare_exit_only=True))
    cases.append(Case("unknown_subcommand", ["bogus"], expect_exit=2, compare_exit_only=True))
    cases.append(Case("missing_arg", ["fetch"], expect_exit=2, compare_exit_only=True))

    # ----- fetch local (fixture server) ----------------------------------
    def fetch_case(name, args, **kw):
        kw.setdefault("needs_server", True)
        env = kw.pop("env", dict(ALLOW_PRIVATE))
        cases.append(Case(name, args, env=env, **kw))

    fetch_case("fetch_article_json", ["fetch", "{url}/article", "--json"], expect_exit=0)
    fetch_case("fetch_article_text", ["fetch", "{url}/article"], expect_exit=0)
    fetch_case("fetch_small", ["fetch", "{url}/small", "--json"], expect_exit=0)
    fetch_case("fetch_raw", ["fetch", "{url}/raw", "--raw", "--json"], expect_exit=0)
    fetch_case(
        "fetch_selector_hit",
        ["fetch", "{url}/selector", "--selector", ".content", "--json"],
        expect_exit=0,
    )
    fetch_case(
        "fetch_selector_missing",
        ["fetch", "{url}/selector", "--selector", ".missing", "--json"],
        expect_exit=0,
    )
    fetch_case("fetch_links", ["fetch", "{url}/links", "--links", "--json"], expect_exit=0)
    fetch_case(
        "fetch_max_chars",
        ["fetch", "{url}/article", "--max-chars", "50", "--json"],
        expect_exit=0,
        expect_stdout_contains=['"truncated": true'],
    )
    fetch_case("fetch_no_remote", ["fetch", "{url}/article", "--no-remote", "--json"], expect_exit=0)
    fetch_case("fetch_404", ["fetch", "{url}/notfound", "--json"], expect_exit=2)
    fetch_case("fetch_403", ["fetch", "{url}/forbidden", "--json"], expect_exit=2)
    fetch_case("fetch_429", ["fetch", "{url}/rate", "--json"], expect_exit=2)
    fetch_case("fetch_503", ["fetch", "{url}/unavailable", "--json"], expect_exit=2)
    fetch_case("fetch_challenge", ["fetch", "{url}/challenge", "--json"], expect_exit=2)
    fetch_case(
        "fetch_challenge_no_remote",
        ["fetch", "{url}/challenge", "--no-remote", "--json"],
        expect_exit=2,
    )
    fetch_case("fetch_redirect", ["fetch", "{url}/redirect", "--json"], expect_exit=0)
    fetch_case("fetch_json", ["fetch", "{url}/json", "--json"], expect_exit=0)
    fetch_case("fetch_text", ["fetch", "{url}/text", "--json"], expect_exit=0)
    fetch_case("fetch_xml", ["fetch", "{url}/xml", "--json"], expect_exit=0)
    fetch_case("fetch_binary", ["fetch", "{url}/binary", "--json"], expect_exit=2)
    fetch_case("fetch_pdf", ["fetch", "{url}/pdf", "--json"], expect_exit=0)
    fetch_case(
        "fetch_robots_allowed",
        ["fetch", "{url}/article", "--robots", "--json"],
        expect_exit=0,
    )
    fetch_case(
        "fetch_robots_denied",
        ["fetch", "{url}/private", "--robots", "--json"],
        expect_exit=2,
    )
    fetch_case(
        "fetch_robots_403",
        ["fetch", "{url}/article", "--robots", "--json"],
        robots_mode="forbid",
        expect_exit=2,
    )
    fetch_case(
        "fetch_allow_private_flag",
        ["fetch", "{url}/text", "--allow-private", "--json"],
        env={},
        expect_exit=0,
    )
    fetch_case(
        "fetch_allow_private_error",
        ["fetch", "http://127.0.0.1:1/private", "--json"],
        needs_server=False,
        env={},
        expect_exit=2,
        expect_stdout_contains=["ozel/yerel"],
    )
    fetch_case(
        "fetch_invalid_scheme",
        ["fetch", "file:///etc/passwd", "--json"],
        needs_server=False,
        env={},
        expect_exit=2,
        expect_stdout_contains=["desteklenmeyen"],
    )
    fetch_case(
        "fetch_output_file",
        ["fetch", "{url}/article", "-o", "out.json"],
        expect_exit=0,
        collect_files=["out.json"],
    )

    # duplicate URL batch, then a cached second batch (request log must show
    # one unique fetch and then no network requests at all).
    cases.append(Case(
        "fetch_duplicate_batch_cache",
        steps=[
            Step(
                ["fetch", "{url}/article", "{url}/article", "--json"],
                env=dict(ALLOW_PRIVATE),
                expect_exit=0,
            ),
            Step(
                ["fetch", "{url}/article", "{url}/article", "--json"],
                env=dict(ALLOW_PRIVATE),
                expect_exit=0,
                expect_stdout_contains=['"cached": true'],
            ),
        ],
        needs_server=True,
    ))

    # ETag/Last-Modified revalidation: step 1 fills cache; the cache mtime is
    # expired; step 2 sends If-None-Match and receives 304.
    cases.append(Case(
        "fetch_etag_revalidate",
        steps=[
            Step(
                ["fetch", "{url}/etag", "--json"],
                env=dict(ALLOW_PRIVATE),
                expect_exit=0,
                expire_cache_after=True,
            ),
            Step(
                ["fetch", "{url}/etag", "--json"],
                env=dict(ALLOW_PRIVATE),
                expect_exit=0,
                expect_stdout_contains=['"revalidated": true'],
            ),
        ],
        needs_server=True,
    ))

    # Stale cache fallback: step 1 caches /flaky; cache is expired and the
    # server switches /flaky to 403; step 2 must return stale:true content.
    cases.append(Case(
        "fetch_stale_cache_fallback",
        steps=[
            Step(
                ["fetch", "{url}/flaky", "--json"],
                env=dict(ALLOW_PRIVATE),
                expect_exit=0,
                expire_cache_after=True,
                control_after={"flaky": "block"},
            ),
            Step(
                ["fetch", "{url}/flaky", "--json"],
                env=dict(ALLOW_PRIVATE),
                expect_exit=0,
                expect_stdout_contains=['"stale": true'],
            ),
        ],
        needs_server=True,
    ))

    return cases


# --------------------------------------------------------------------------
# Normalisation / comparison helpers
# --------------------------------------------------------------------------

def replace_base(text, base_url):
    if not text or not base_url:
        return text
    text = text.replace(base_url, BASE_PLACEHOLDER)
    # trafilatura sometimes reports meta.sitename as host:port only.
    hostport = base_url.split("://", 1)[-1]
    if hostport:
        text = text.replace(hostport, BASE_PLACEHOLDER.split("://", 1)[-1])
    return text


_DOCTOR_PY_RE = re.compile(r"^(web\.py (v\d+) \| Python )(.+)$", re.M)
_DOCTOR_DEP_RE = re.compile(r"^(  \S+)\s+(?:OK|YOK)(?: +\S+)? *$", re.M)


def normalize_doctor_text(text):
    text = _DOCTOR_PY_RE.sub(lambda m: m.group(1) + "<PYVER>", text)

    def dep(m):
        return m.group(1) + " <DEP>"

    return _DOCTOR_DEP_RE.sub(dep, text)


def normalize_obj(obj, base_url, in_deps=False, doctor=False):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in VOLATILE_MASK_KEYS:
                out[k] = "<MS>"
            elif k in AGE_KEYS:
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    out[k] = "<AGE>"
                else:
                    out[k] = v
            elif doctor and not in_deps and k == "python":
                out[k] = "<PYVER>"
            elif in_deps and k == "installed":
                out[k] = "<DEPINST>"
            elif in_deps and k == "version":
                out[k] = "<DEPVER>"
            elif doctor and not in_deps and k == "deps":
                out[k] = normalize_obj(v, base_url, in_deps=True, doctor=doctor)
            else:
                out[k] = normalize_obj(v, base_url, in_deps=in_deps, doctor=doctor)
        return out
    if isinstance(obj, list):
        return [normalize_obj(x, base_url, in_deps=in_deps, doctor=doctor) for x in obj]
    if isinstance(obj, str):
        return replace_base(obj, base_url)
    return obj


def structural_equal(a, b):
    """Compare parsed JSON structurally, preserving object key order."""
    if type(a) is not type(b):
        # int/float distinction: Python json loads 1 vs 1.0; keep strict.
        return False
    if isinstance(a, dict):
        if list(a.keys()) != list(b.keys()):
            return False
        return all(structural_equal(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(structural_equal(x, y) for x, y in zip(a, b))
    return a == b


def normalize_stdout(case, data, base_url):
    """Return (kind, value): ('json', normalized_obj) or ('text', str)."""
    text = data.decode("utf-8", errors="replace")
    try:
        obj = json.loads(text)
        if isinstance(obj, (dict, list)):
            return ("json", normalize_obj(
                obj, base_url, doctor=case.name.startswith("doctor")
            ))
    except Exception:
        pass
    text = replace_base(text, base_url)
    if case.name == "doctor_text":
        text = normalize_doctor_text(text)
    return ("text", text)


def compare_stdout(case, py_bytes, py_base, gold_bytes, gold_base_or_none):
    """Compare one side's stdout against another after normalisation."""
    a_kind, a_val = normalize_stdout(case, py_bytes, py_base)
    gold_base = gold_base_or_none if gold_base_or_none is not None else ""
    b_kind, b_val = normalize_stdout(case, gold_bytes, gold_base)
    if a_kind != b_kind:
        return False, f"kind mismatch: {a_kind} vs {b_kind}"
    if a_kind == "json":
        if not structural_equal(a_val, b_val):
            return False, "JSON structure differs"
    else:
        if a_val != b_val:
            return False, "text differs"
    return True, ""


def _json_diff_lines(a, b, path="$", out=None, limit=8):
    if out is None:
        out = []
    if len(out) >= limit:
        return out
    if type(a) is not type(b):
        out.append(f"{path}: py type {type(a).__name__}={a!r} vs blood type {type(b).__name__}={b!r}")
        return out
    if isinstance(a, dict):
        ak = list(a.keys()); bk = list(b.keys())
        if ak != bk:
            missing = [k for k in ak if k not in b]
            extra = [k for k in bk if k not in a]
            if missing: out.append(f"{path}: missing keys in blood {missing}")
            if extra: out.append(f"{path}: extra keys in blood {extra}")
            if not missing and not extra and ak != bk:
                out.append(f"{path}: key order py={ak} vs blood={bk}")
            for k in ak:
                if k in b and len(out) < limit:
                    _json_diff_lines(a[k], b[k], f"{path}.{k}", out, limit)
            return out
        for k in ak:
            if len(out) >= limit: break
            _json_diff_lines(a[k], b[k], f"{path}.{k}", out, limit)
        return out
    if isinstance(a, list):
        if len(a) != len(b):
            out.append(f"{path}: list len py={len(a)} vs blood={len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            if len(out) >= limit: break
            _json_diff_lines(x, y, f"{path}[{i}]", out, limit)
        return out
    if a != b:
        out.append(f"{path}: py={a!r} vs blood={b!r}")
    return out


def _diff_detail(case, py_bytes, py_base, blood_bytes, blood_base):
    """Short human-readable difference summary for a failing comparison."""
    ak, av = normalize_stdout(case, py_bytes, py_base)
    bk, bv = normalize_stdout(case, blood_bytes, blood_base)
    if ak != bk:
        return [f"kind py={ak} vs blood={bk}"]
    if ak == "json":
        lines = _json_diff_lines(av, bv)
        return lines[:8] or ["JSON differs"]
    a_txt = av; b_txt = bv
    n = min(len(a_txt), len(b_txt))
    idx = next((i for i in range(n) if a_txt[i] != b_txt[i]), n)
    lo = max(0, idx - 40)
    return [f"text first differs at {idx}: py={a_txt[lo:lo+120]!r} vs blood={b_txt[lo:lo+120]!r}"]


_URLLIB3_WARN_RE = re.compile(
    r"(?m)^.*DependencyWarning: SOCKS support in urllib3.*\n"
    r"  warnings\.warn\(\n"
)


def normalize_stderr(case, data, base_url):
    text = data.decode("utf-8", errors="replace")
    text = replace_base(text, base_url)
    # Third-party import noise emitted by the Python environment (urllib3
    # spans missing PySocks); not produced by web.py itself.
    text = _URLLIB3_WARN_RE.sub("", text)
    return text


def expected_exit_code_for_step(case, idx):
    step = case.steps[idx]
    return step.expect_exit


# --------------------------------------------------------------------------
# Fixture server + side execution
# --------------------------------------------------------------------------

def _change_control(base_url, params):
    qs = "&".join("%s=%s" % (k, v) for k, v in params.items())
    req = urllib.request.Request(base_url + "/control?" + qs)
    with urllib.request.urlopen(req, timeout=5) as resp:
        resp.read()


def _read_jsonl(path):
    if not os.path.exists(path):
        return []
    entries = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except Exception:
                pass
    return entries


def _filter_log(entries):
    out = []
    for e in entries:
        path = e.get("path", "")
        if path.startswith("/control"):
            continue
        out.append({
            "method": e.get("method", ""),
            "path": path,
            "headers": e.get("headers", {}),
            "body": e.get("body", ""),
        })
    return out


def _expire_cache(side_dir):
    """Make every cache file look older than any TTL."""
    now = time.time()
    old = now - 7200
    for root_name in (".cache", "cache"):
        root = os.path.join(side_dir, root_name)
        if not os.path.isdir(root):
            continue
        for dirpath, _dirs, files in os.walk(root):
            for fn in files:
                p = os.path.join(dirpath, fn)
                try:
                    os.utime(p, (old, old))
                except OSError:
                    pass


def _collect_file(side_dir, rel):
    p = os.path.join(side_dir, rel)
    if not os.path.exists(p):
        return None
    with open(p, "rb") as fh:
        return fh.read()


def _run_side(side, case, side_dir, server_log, base_url):
    """Run all steps of a case for one implementation side.

    Returns a dict with per-step results, collected files and request logs.
    """
    steps_out = []
    log_path = server_log
    seen_log_count = 0

    if side == "python":
        if not ORACLE_PATH_GLOBAL or not os.path.isfile(ORACLE_PATH_GLOBAL):
            raise RuntimeError("Python oracle not found: %s" % (
                ORACLE_PATH_GLOBAL or DEFAULT_ORACLE))
        os.makedirs(side_dir, exist_ok=True)
        shutil.copy2(ORACLE_PATH_GLOBAL, os.path.join(side_dir, "web.py"))

    for idx, step in enumerate(case.steps):
        args = [
            a.replace("{url}", base_url or "").replace("{tmp}", side_dir)
            for a in step.args
        ]
        env_extra = dict(step.env) if step.env is not None else {}
        if side == "blood":
            env_extra.setdefault("BLOODWEB_CACHE_DIR", os.path.join(side_dir, "cache"))
        env = clean_env(env_extra)

        stdout, stderr, exit_code = _execute(side, args, side_dir, env)
        entries = _filter_log(_read_jsonl(log_path)) if log_path else []
        step_entries = entries[seen_log_count:]
        seen_log_count = len(entries)

        files = {}
        for rel in step.collect_files:
            data = _collect_file(side_dir, rel)
            if data is not None:
                files[rel] = data

        steps_out.append({
            "exit_code": exit_code,
            "stdout": stdout,
            "stderr": stderr,
            "request_log": step_entries,
            "files": files,
        })

        # Post-step hooks.
        if step.expire_cache_after:
            _expire_cache(side_dir)
        if step.control_after and base_url:
            _change_control(base_url, step.control_after)

    return steps_out


def _execute(side, args, side_dir, env):
    if side == "python":
        webpy_copy = os.path.join(side_dir, "web.py")
        cmd = [sys.executable, webpy_copy] + args
    else:
        cmd = [BLOOD_BIN_GLOBAL] + args
    proc = subprocess.run(cmd, cwd=side_dir, env=env, capture_output=True)
    return proc.stdout, proc.stderr, proc.returncode


BLOOD_BIN_GLOBAL = None
ORACLE_PATH_GLOBAL = None


class _ServerCtx:
    def __init__(self, log_path, robots_mode):
        self.log_path = log_path
        self.robots_mode = robots_mode
        self.proc = None
        self.info = None

    def __enter__(self):
        cmd = [
            sys.executable, "-m", "harness.server",
            "--log", self.log_path,
            "--robots-mode", self.robots_mode,
        ]
        self.proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            cwd=REPO,
        )
        line = self.proc.stdout.readline()
        if not line:
            err = self.proc.stderr.read()
            raise RuntimeError("fixture server failed to start: " + err)
        self.info = json.loads(line)
        return self.info

    def __exit__(self, *exc):
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()


def run_side_with_server(case, side, side_dir):
    """Start a fresh server (if needed) and run all steps for one side."""
    if not case.needs_server:
        return _run_side(side, case, side_dir, None, None), None

    os.makedirs(side_dir, exist_ok=True)
    log_path = os.path.join(os.path.dirname(side_dir), "%s.%s.log.jsonl" % (case.name, side))
    if os.path.exists(log_path):
        os.remove(log_path)
    with _ServerCtx(log_path, case.robots_mode) as srv:
        base_url = "http://%s:%d" % (srv["host"], srv["port"])
        out = _run_side(side, case, side_dir, log_path, base_url)
        return out, base_url


# --------------------------------------------------------------------------
# Golden persistence and comparisons
# --------------------------------------------------------------------------

def _b64(data):
    return base64.b64encode(data).decode("ascii")


def _unb64(s):
    return base64.b64decode(s.encode("ascii"))


def _serialize_side(steps_out, base_url):
    steps = []
    for s in steps_out:
        steps.append({
            "exit_code": s["exit_code"],
            "stdout_b64": _b64(s["stdout"]),
            "stderr_b64": _b64(s["stderr"]),
            "request_log": s["request_log"],
            "files": {k: _b64(v) for k, v in s["files"].items()},
        })
    return {
        "base_url": base_url,
        "steps": steps,
    }


def _load_golden(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _save_golden(path, serial):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(serial, fh, ensure_ascii=False, indent=2, sort_keys=True)


def _compare_steps(case, actual_steps, actual_base, golden, label):
    """Compare actual side results against golden data.  Returns (ok, msgs)."""
    msgs = []
    gsteps = golden["steps"]
    gold_base = golden.get("base_url")
    if len(actual_steps) != len(gsteps):
        return False, ["step count %d != golden %d" % (len(actual_steps), len(gsteps))]

    for idx, (act, gold) in enumerate(zip(actual_steps, gsteps)):
        if act["exit_code"] != gold["exit_code"]:
            msgs.append("step %d exit %d != golden %d" % (idx, act["exit_code"], gold["exit_code"]))
            continue

        if not case.compare_exit_only:
            g_out = _unb64(gold["stdout_b64"])
            ok, why = compare_stdout(case, act["stdout"], actual_base or "", g_out, gold_base)
            if not ok:
                msgs.append("step %d stdout %s" % (idx, why))
                for ln in _diff_detail(case, g_out, gold_base or "", act["stdout"], actual_base or ""):
                    msgs.append("    " + ln)
            g_err = _unb64(gold["stderr_b64"])
            a_err = normalize_stderr(case, act["stderr"], actual_base or "")
            g_err_txt = normalize_stderr(case, g_err, gold_base or "")
            if a_err != g_err_txt:
                msgs.append("step %d stderr differs" % idx)

        # Request log compare by (method, path) sequence.
        seq_act = [(e["method"], e["path"]) for e in act["request_log"]]
        seq_gold = [(e["method"], e["path"]) for e in gold.get("request_log", [])]
        if seq_act != seq_gold:
            msgs.append("step %d request log %r != golden %r" % (idx, seq_act, seq_gold))

        # Collected files.
        gfiles = gold.get("files", {})
        if set(act["files"]) != set(gfiles):
            msgs.append("step %d files %r != golden %r" % (
                idx, sorted(act["files"]), sorted(gfiles)))
        else:
            for name, raw in act["files"].items():
                graw = _unb64(gfiles[name])
                ok, why = _compare_file(name, raw, actual_base or "", graw, gold_base)
                if not ok:
                    msgs.append("step %d file %s %s" % (idx, name, why))

    return (len(msgs) == 0), msgs


def _compare_file(name, a_raw, a_base, b_raw, b_base):
    if name.endswith(".json"):
        try:
            a_obj = normalize_obj(json.loads(a_raw.decode("utf-8")), a_base)
            b_obj = normalize_obj(json.loads(b_raw.decode("utf-8")), b_base or "")
            return structural_equal(a_obj, b_obj), "JSON differs"
        except Exception as e:
            return False, "JSON parse error: %s" % e
    a_txt = replace_base(a_raw.decode("utf-8", errors="replace"), a_base)
    b_txt = replace_base(b_raw.decode("utf-8", errors="replace"), b_base or "")
    return (a_txt == b_txt), "text differs"


def _compare_blood_vs_python(case, py_steps, py_base, blood_steps, blood_base):
    msgs = []
    if len(py_steps) != len(blood_steps):
        return False, ["step count differs"]
    for idx, (a, b) in enumerate(zip(py_steps, blood_steps)):
        if a["exit_code"] != b["exit_code"]:
            msgs.append("step %d exit %d (py) != %d (blood)" % (idx, a["exit_code"], b["exit_code"]))
            continue
        if case.compare_exit_only:
            continue
        ok, why = compare_stdout(case, b["stdout"], blood_base or "", a["stdout"], py_base)
        if not ok:
            msgs.append("step %d stdout %s" % (idx, why))
            for ln in _diff_detail(case, a["stdout"], py_base or "", b["stdout"], blood_base or ""):
                msgs.append("    " + ln)
        if normalize_stderr(case, a["stderr"], py_base or "") != normalize_stderr(
            case, b["stderr"], blood_base or ""
        ):
            msgs.append("step %d stderr differs" % idx)
        seq_py = [(e["method"], e["path"]) for e in a["request_log"]]
        seq_b = [(e["method"], e["path"]) for e in b["request_log"]]
        if seq_py != seq_b:
            msgs.append("step %d request log %r (py) != %r (blood)" % (idx, seq_py, seq_b))
        if set(a["files"]) != set(b["files"]):
            msgs.append("step %d files differ" % idx)
        else:
            for name in a["files"]:
                ok, why = _compare_file(name, b["files"][name], blood_base or "",
                                        a["files"][name], py_base)
                if not ok:
                    msgs.append("step %d file %s %s" % (idx, name, why))
    return (len(msgs) == 0), msgs


# --------------------------------------------------------------------------
# Runner
# --------------------------------------------------------------------------

def resolve_path(path):
    """Resolve a user-supplied path against the invocation working directory."""
    return os.path.abspath(os.path.expanduser(path))


def _describe_path(raw, resolved):
    if raw == resolved:
        return repr(resolved)
    return "%r (resolved to %r)" % (raw, resolved)


class Runner:
    def __init__(self, blood_bin=None, oracle_path=None, keep_tmp=False, verbose=False):
        global BLOOD_BIN_GLOBAL, ORACLE_PATH_GLOBAL
        self.blood_bin_raw = blood_bin
        self.blood_bin = resolve_path(blood_bin) if blood_bin else None
        self.blood_missing = False
        self.blood_error = None
        self.oracle_path = oracle_path
        ORACLE_PATH_GLOBAL = oracle_path
        if self.blood_bin:
            if not os.path.isfile(self.blood_bin):
                BLOOD_BIN_GLOBAL = None
                self.blood_missing = True
                self.blood_error = "Blood binary %s does not exist or is not a regular file." % (
                    _describe_path(self.blood_bin_raw, self.blood_bin))
            elif not os.access(self.blood_bin, os.X_OK):
                BLOOD_BIN_GLOBAL = None
                self.blood_missing = True
                self.blood_error = "Blood binary %s is not executable." % (
                    _describe_path(self.blood_bin_raw, self.blood_bin))
            else:
                BLOOD_BIN_GLOBAL = self.blood_bin
        else:
            BLOOD_BIN_GLOBAL = None
            self.blood_missing = True
        self.keep_tmp = keep_tmp
        self.verbose = verbose

    def run(self, mode, case_filter=None):
        cases = build_cases()
        if case_filter:
            cases = [
                c for c in cases
                if any(fnmatch.fnmatch(c.name, p) for p in case_filter)
            ]
            if not cases:
                print("No case matches %r" % (case_filter,), file=sys.stderr)
                return 2

        if mode == "list":
            for c in cases:
                print(c.name)
            return 0

        if mode == "golden-only":
            if not self.blood_bin:
                print("ERROR: --golden-only requires a Blood binary "
                      "(--blood-bin PATH or BLOODWEB_BIN).", file=sys.stderr)
                return 2
            if self.blood_missing:
                print("ERROR: %s" % self.blood_error, file=sys.stderr)
                return 2
        elif mode == "check":
            if not self.blood_bin:
                print("NOTE: Blood binary not configured (--blood-bin / BLOODWEB_BIN). "
                      "Blood side will be skipped; Python oracle is compared to goldens.")
            elif self.blood_missing:
                print("NOTE: %s Blood side will be skipped; Python oracle is "
                      "compared to goldens." % self.blood_error)

        os.makedirs(GOLDEN_DIR, exist_ok=True)

        failed = []
        for case in cases:
            try:
                ok = self._run_case(case, mode)
            except Exception as exc:
                print("[ERROR] %s: %s" % (case.name, exc), file=sys.stderr)
                if self.verbose:
                    import traceback
                    traceback.print_exc()
                ok = False
            if not ok:
                failed.append(case.name)

        passed = len(cases) - len(failed)
        print("\n" + "=" * 70)
        print("Mode: %s  Cases: %d  Passed: %d  Failed: %d" % (
            mode, len(cases), passed, len(failed)))
        if failed:
            print("Failed cases: " + ", ".join(failed))
            return 1
        return 0

    def _validate_expectations(self, case, steps, label):
        for i, (step, res) in enumerate(zip(case.steps, steps)):
            if step.expect_exit is not None and res["exit_code"] != step.expect_exit:
                print("[FAIL] %s step %d: %s exit %d != expected %d" % (
                    case.name, i, label, res["exit_code"], step.expect_exit), file=sys.stderr)
                self._print_side_detail(res)
                return False
            out_txt = res["stdout"].decode("utf-8", errors="replace")
            err_txt = res["stderr"].decode("utf-8", errors="replace")
            for needle in step.expect_stdout_contains:
                if needle not in out_txt:
                    print("[FAIL] %s step %d: expected %r in stdout" % (
                        case.name, i, needle), file=sys.stderr)
                    self._print_side_detail(res)
                    return False
            for needle in step.expect_stderr_contains:
                if needle not in err_txt:
                    print("[FAIL] %s step %d: expected %r in stderr" % (
                        case.name, i, needle), file=sys.stderr)
                    self._print_side_detail(res)
                    return False
        return True

    def _run_golden_case(self, case, root):
        golden_path = os.path.join(GOLDEN_DIR, case.name + ".json")
        if not os.path.exists(golden_path):
            print("[FAIL] %s: golden file missing (%s); "
                  "--golden-only never records goldens." % (case.name, golden_path),
                  file=sys.stderr)
            return False
        if case.skip_for_blood:
            print("[SKIP] Blood side skipped for %s by case config" % case.name)
            return True
        golden = _load_golden(golden_path)
        blood_dir = os.path.join(root, "blood")
        os.makedirs(blood_dir, exist_ok=True)
        blood_steps, blood_base = run_side_with_server(case, "blood", blood_dir)
        if self.verbose:
            for i, s in enumerate(blood_steps):
                print("  blood step %d exit=%d log=%r" % (
                    i, s["exit_code"], [(e["method"], e["path"]) for e in s["request_log"]]))
        if not self._validate_expectations(case, blood_steps, "Blood"):
            return False
        ok, msgs = _compare_steps(case, blood_steps, blood_base, golden, "blood")
        if not ok:
            print("[FAIL] %s: Blood vs golden:" % case.name, file=sys.stderr)
            for m in msgs:
                print("  - " + m, file=sys.stderr)
            return False
        print("[CHECK] Blood golden parity OK for %s" % case.name)
        print("[PASS] %s" % case.name)
        return True

    def _run_case(self, case, mode):
        print("\n--- %s ---" % case.name)
        root = tempfile.mkdtemp(prefix="webpy_harness_%s_" % case.name)
        try:
            if mode == "golden-only":
                return self._run_golden_case(case, root)

            py_dir = os.path.join(root, "python")
            os.makedirs(py_dir, exist_ok=True)
            py_steps, py_base = run_side_with_server(case, "python", py_dir)

            if self.verbose:
                for i, s in enumerate(py_steps):
                    print("  py step %d exit=%d log=%r" % (
                        i, s["exit_code"], [(e["method"], e["path"]) for e in s["request_log"]]))

            if not self._validate_expectations(case, py_steps, "Python"):
                return False

            golden_path = os.path.join(GOLDEN_DIR, case.name + ".json")

            if mode == "record":
                _save_golden(golden_path, _serialize_side(py_steps, py_base))
                print("[RECORD] %s" % case.name)
                recorded = True
            elif not os.path.exists(golden_path):
                _save_golden(golden_path, _serialize_side(py_steps, py_base))
                print("[RECORD] %s (created missing golden)" % case.name)
                recorded = True
            else:
                recorded = False
                golden = _load_golden(golden_path)
                ok, msgs = _compare_steps(case, py_steps, py_base, golden, "python")
                if not ok:
                    print("[FAIL] %s: Python vs golden:" % case.name, file=sys.stderr)
                    for m in msgs:
                        print("  - " + m, file=sys.stderr)
                    return False

            # Blood side.
            if mode == "check":
                if case.skip_for_blood:
                    print("[SKIP] Blood side skipped for %s by case config" % case.name)
                elif self.blood_missing:
                    if not recorded:
                        print("[SKIP] Blood side skipped (missing binary) for %s" % case.name)
                else:
                    blood_dir = os.path.join(root, "blood")
                    os.makedirs(blood_dir, exist_ok=True)
                    blood_steps, blood_base = run_side_with_server(case, "blood", blood_dir)
                    ok, msgs = _compare_blood_vs_python(
                        case, py_steps, py_base, blood_steps, blood_base)
                    if not ok:
                        print("[FAIL] %s: Blood vs Python:" % case.name, file=sys.stderr)
                        for m in msgs:
                            print("  - " + m, file=sys.stderr)
                        return False
                    print("[CHECK] Blood parity OK for %s" % case.name)

            print("[PASS] %s" % case.name)
            return True
        finally:
            if self.keep_tmp:
                print("[KEEP_TMP] %s" % root)
            else:
                shutil.rmtree(root, ignore_errors=True)

    def _print_side_detail(self, res):
        if not self.verbose:
            return
        print("  stdout:", res["stdout"].decode("utf-8", errors="replace")[:1000], file=sys.stderr)
        print("  stderr:", res["stderr"].decode("utf-8", errors="replace")[:1000], file=sys.stderr)


def resolve_oracle(explicit=None):
    """Resolve the Python oracle path: --oracle > WEBPY_REFERENCE > reference/web.py.

    User-supplied relative paths are resolved against the invocation working
    directory so the oracle copy still works from the per-case temp directory.
    """
    if explicit:
        return resolve_path(explicit)
    env_path = os.environ.get("WEBPY_REFERENCE")
    if env_path:
        return resolve_path(env_path)
    if os.path.isfile(DEFAULT_ORACLE):
        return DEFAULT_ORACLE
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Differential harness for web.py vs Blood CLI")
    ap.add_argument("--golden-only", action="store_true",
                    help="compare the Blood binary directly to recorded goldens "
                         "(no Python oracle required)")
    ap.add_argument("--python-only", action="store_true",
                    help="run only the Python oracle against goldens (records missing goldens)")
    ap.add_argument("--all", dest="run_all", action="store_true", help="run all cases")
    ap.add_argument("--record", action="store_true", help="record Python outputs as goldens")
    ap.add_argument("--check", action="store_true", help="compare Python and Blood")
    ap.add_argument("--case", action="append", help="case name or glob (may repeat)")
    ap.add_argument("--list", action="store_true", help="list cases")
    ap.add_argument("--blood-bin", dest="blood_bin", help="Blood CLI binary path")
    ap.add_argument("--oracle", help="Python web.py oracle path "
                                     "(or env WEBPY_REFERENCE; fallback reference/web.py)")
    ap.add_argument("--keep-tmp", action="store_true", help="keep temporary directories")
    ap.add_argument("--verbose", action="store_true", help="verbose output")
    args = ap.parse_args(argv)

    if args.list:
        return Runner().run("list")

    if args.record + args.check + args.python_only + args.golden_only > 1:
        print("Choose at most one of --golden-only, --record, --check, --python-only",
              file=sys.stderr)
        return 2

    if args.record:
        mode = "record"
    elif args.golden_only:
        mode = "golden-only"
    elif args.python_only:
        mode = "python-only"
    else:
        mode = "check"

    oracle = None
    if mode != "golden-only":
        oracle = resolve_oracle(args.oracle)
        if not oracle:
            print("ERROR: Python oracle not found. Pass --oracle PATH or set "
                  "WEBPY_REFERENCE (fallback: reference/web.py is not present).",
                  file=sys.stderr)
            return 2
        if not os.path.isfile(oracle):
            print("ERROR: Python oracle not found or not a file: %s" % oracle,
                  file=sys.stderr)
            return 2

    blood_bin = args.blood_bin or os.environ.get("BLOODWEB_BIN")
    runner = Runner(blood_bin=blood_bin, oracle_path=oracle,
                    keep_tmp=args.keep_tmp, verbose=args.verbose)
    if mode == "python-only":
        # python-only never runs Blood, but still reports missing binary cleanly
        runner.blood_missing = True
        runner.blood_bin = None
    return runner.run(mode=mode, case_filter=args.case)


if __name__ == "__main__":
    sys.exit(main())
