#!/usr/bin/env python3
"""Recover an inline tool result from the session transcript, so nothing is retyped.

Usage:
  recover.py --needle <substring> <out>          last tool result containing <substring>, written verbatim
  recover.py --gmail-raw <message_id> <out.json> the get_message RAW result for that id (JSON with 'raw')
  recover.py --spill <path> <out>                copy a spilled tool-result file (no-op convenience)
  recover.py --list                              every transcript it reads (top-level and subagent), oldest first,
                                                 with its number of tool results; never their content
  --root <projects dir> (any mode, repeatable; or IDP_TRANSCRIPT_ROOT, ':'-separated) reads only that projects tree
  instead of ~/.claude/projects, /root/.claude/projects and /home/*/.claude/projects.
Transcripts (12.12.2026): the session's own (projects/*/*.jsonl) and its subagents' (projects/*/*/subagents/*.jsonl),
read the same way; the newest result wins.
Exit 1 with a message when nothing matches.
"""
import sys, os, glob, json, re

DEFAULT_ROOTS = ("~/.claude/projects", "/root/.claude/projects", "/home/*/.claude/projects")
ROOTS = []   # set by --root / IDP_TRANSCRIPT_ROOT; empty: DEFAULT_ROOTS


def transcript_paths():
    """Every transcript under the projects roots: top-level (<root>/*/*.jsonl) and subagent
    (<root>/*/*/subagents/*.jsonl), oldest first by modification time."""
    roots = ROOTS or [r for r in os.environ.get("IDP_TRANSCRIPT_ROOT", "").split(os.pathsep) if r] or list(DEFAULT_ROOTS)
    out = []
    for r in roots:
        r = os.path.expanduser(r)
        out += glob.glob(os.path.join(r, "*", "*.jsonl")) + glob.glob(os.path.join(r, "*", "*", "subagents", "*.jsonl"))
    return sorted(set(out), key=lambda p: (os.path.getmtime(p), p))


def iter_results(path):
    with open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            if '"tool_result"' not in line:
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            msg = d.get("message") or {}
            content = msg.get("content")
            if not isinstance(content, list):
                continue
            for it in content:
                if not (isinstance(it, dict) and it.get("type") == "tool_result"):
                    continue
                body = it.get("content")
                if isinstance(body, list):
                    body = "".join(b.get("text", "") for b in body if isinstance(b, dict))
                if isinstance(body, str):
                    yield body
            tur = d.get("toolUseResult")
            if isinstance(tur, str):
                yield tur
            elif isinstance(tur, (dict, list)):
                yield json.dumps(tur)


def owns(body, needle):
    """True when the result itself is the file named by `needle`: its top-level id equals it or its
    viewUrl carries it. Drive docs link to each other, so a fileId inside the text is not enough
    (27.09.2026: the ICU doc links the neuro doc, and --needle <ICU id> returned the neuro doc)."""
    try:
        o = json.loads(body[body.find("{"):body.rfind("}") + 1])
    except Exception:
        return False
    return isinstance(o, dict) and (o.get("id") == needle or "/d/%s/" % needle in (o.get("viewUrl") or ""))


def find(needle):
    best = own = None
    for p in transcript_paths():
        for body in iter_results(p):
            if needle in body:
                best = body
                if owns(body, needle):
                    own = body
    if own is None and best is not None and re.fullmatch(r"[A-Za-z0-9_-]{25,}", needle):
        print("recover: WARNING no result is itself file %s; returning the last one that mentions it, check its title" % needle)
    return own or best


def main(argv):
    argv = list(argv)
    while "--root" in argv:
        i = argv.index("--root")
        if i + 1 >= len(argv):
            print(__doc__); return 2
        ROOTS.append(argv[i + 1]); del argv[i:i + 2]
    if argv[:1] == ["--list"]:
        paths = transcript_paths()
        for p in paths:
            kind = "subagent" if os.path.basename(os.path.dirname(p)) == "subagents" else "top"
            print("%s\t%d tool result(s)\t%s" % (kind, sum(1 for _ in iter_results(p)), p))
        print("recover: %d transcript(s)" % len(paths)); return 0
    if len(argv) < 3:
        print(__doc__); return 2
    mode, key, out = argv[0], argv[1], argv[2]
    if mode == "--spill":
        data = open(key, encoding="utf-8").read()
        open(out, "w", encoding="utf-8").write(data); print("copied", len(data), "chars"); return 0
    if mode == "--needle":
        body = find(key)
        if body is None:
            print("recover: no tool result contains", key); return 1
        open(out, "w", encoding="utf-8").write(body)
        print("recovered", len(body), "chars ->", out); return 0
    if mode == "--gmail-raw":
        body = None
        for p in transcript_paths():
            for b in iter_results(p):
                if ('"id":"%s"' % key in b or '"id": "%s"' % key in b) and '"raw"' in b:
                    body = b
        if body is None:  # OVERLAY_6 4h
            print("recover: no RAW result for message %s in the transcript. If get_message ran before a context "
                  "compaction its result is gone: fetch again with get_message (messageFormat RAW), then re-run." % key); return 1
        start = body.find("{")
        try:
            obj = json.loads(body[start:body.rfind("}") + 1])
        except ValueError:
            print("recover: the RAW result for %s is truncated or summarised (context compaction?): fetch again with "
                  "get_message (messageFormat RAW), then re-run." % key); return 1
        json.dump(obj, open(out, "w", encoding="utf-8"))
        print("recovered RAW for", key, "raw chars", len(obj.get("raw", "")), "->", out); return 0
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
