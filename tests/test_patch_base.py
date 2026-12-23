#!/usr/bin/env python3
"""The state patch is built on the state the Drive chain unpacks to, not on an in/state.json that state_merge or
absence-reset edited (23.12.2026), fictional data only.

Usage: test_patch_base.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "PATCH BASE TESTS OK" at the end.

Each case: a chain (base 05.09. + patch 06.09.), unpackchain into in/state.json, an edit, prep / build / post, then
unpackchain of base + old patch + the new files: it must equal out/state_new.json.
  merge, reset, plain   replayed as a patch; plain (no edit) gives the patch the old code gives
  badcopy               no edit, a bad in/state_chain.json: still a patch, on in/state.json
  nocopy, stale         edited, but no usable in/state_chain.json: a full base
  nosha, nochain        edited, no sha256 in in/chain.txt or no such file: a full base
  M, D                  a mutant of run.py and the code before this change: the merge case does not replay
"""
import json, os, re, shutil, subprocess, sys

I, W, SRC = os.path.abspath(sys.argv[1]), sys.argv[2], os.path.abspath(sys.argv[3])
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W).startswith(_REPO + os.sep) or os.path.abspath(W) in (_REPO, "/"):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
sys.path.insert(0, os.path.join(_REPO, "tests"))
import pinned_tree  # noqa: E402

os.environ.setdefault("IDP_RECIPIENT", "user@example.invalid")
DATE, DUP, PRI = "2026-09-07", "P0099", "P0001"


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def J(p, o=None):
    if o is None:
        return json.load(open(p, encoding="utf-8"))
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False)


def run(*args):
    r = subprocess.run([sys.executable] + [str(x) for x in args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def must(name, *args):
    rc, o = run(*args)
    if rc:
        ok(name, False, o)
    return o


# the chain: a base of 05.09. and the patch to 06.09., with a duplicate record of P0001 (off the list, so the unmerged days run too)
CHAIN = os.path.join(W, "chain")
os.makedirs(CHAIN)
s6 = J(os.path.join(SRC, "in", "state.json"))
s6["patients"][DUP] = dict(s6["patients"][PRI], name="Zulu Othername", aliases=["Zulu Othernam"], mrn="", first_seen="2026-09-01",
                           synth={}, abx_history=[], pendings_state=[], active=False, archived="2026-09-04",
                           archived_reason="signed off")
s6.update({"test_pad_%d" % i: "x" * 10000 for i in range(6)})   # invented bulk: the patch stays under 60% of the state, as on a real day
s6["absent_slots"]["floors"] = [60, 60, 60]
s5 = json.loads(json.dumps(s6))
s5["date"] = "2026-09-05"
s5["patients"][PRI]["last_seen"] = "2026-09-05"
J(os.path.join(W, "s5.json"), s5)
J(os.path.join(W, "s6.json"), s6)
must("pack", os.path.join(I, "state_io.py"), "pack", os.path.join(W, "s5.json"), os.path.join(W, "base"), "12000")
must("patch", os.path.join(I, "drive_state.py"), "patch", os.path.join(W, "s5.json"), os.path.join(W, "s6.json"), os.path.join(W, "p6"))
for d in ("base", "p6"):
    for f in os.listdir(os.path.join(W, d)):
        if f.endswith(".txt"):
            shutil.copy(os.path.join(W, d, f), os.path.join(CHAIN, "%s_%s" % (d, f)))


def day(name, tool, edit=None, tweak=None):
    """One run day on the chain -> dict(state_new, index, files, post, chain, rebuilt)."""
    S = os.path.join(W, name)
    shutil.copytree(SRC, S)
    st = os.path.join(S, "in", "state.json")
    o = must(name + "_unpackchain", os.path.join(tool, "drive_state.py"), "unpackchain", CHAIN, st)
    ok(name + "_chain_ok", "CHAIN OK: base 2026-09-05 + 1 patch(es) 2026-09-06 -> state dated 2026-09-06" in o, o)
    open(os.path.join(S, "in", "chain.txt"), "w").write(o)
    if edit == "merge":
        must(name + "_merge", os.path.join(tool, "state_merge.py"), st, DUP, PRI)
    elif edit == "reset":
        must(name + "_reset", os.path.join(tool, "run.py"), "absence-reset", "--doc", "floors", "--state", st)
    if edit:
        ok(name + "_edited", J(st) != s6)
    if tweak:
        tweak(os.path.join(S, "in"))
    R = os.path.join(tool, "run.py")
    must(name + "_prep", R, "prep", "--date", DATE, "--work", S)
    must(name + "_build", R, "build", "--date", DATE, "--long-date", "7 September 2026", "--work", S)
    r = {"post": must(name + "_post", R, "post", "--date", DATE, "--work", S)}
    ops = os.path.join(S, "out", "post_ops")
    r["index"] = open(os.path.join(ops, "INDEX.txt")).read()
    r["files"] = J(os.path.join(ops, [n for n in os.listdir(ops) if n.endswith("_state_parts.json")][0]))
    drive = os.path.join(S, "drive")   # the Drive folder the next morning
    shutil.copytree(CHAIN, drive)
    for i, f in enumerate(r["files"]):
        shutil.copy(os.path.join(S, f["path"]), os.path.join(drive, "new_%02d.txt" % i))
    r["texts"] = [open(os.path.join(S, f["path"]), encoding="utf-8").read() for f in r["files"]]
    r["chain"] = must(name + "_next_unpackchain", os.path.join(tool, "drive_state.py"), "unpackchain", drive, os.path.join(S, "next.json"))
    r["new"], r["next"] = J(os.path.join(S, "out", "state_new.json")), J(os.path.join(S, "next.json"))
    return r


def is_patch(r):
    return "State: patch IDP State Patch %s on the morning's chain" % DATE in r["index"] and r["files"][0]["title"].startswith("IDP State Patch")


def replays(r, n):
    return "sha mismatch" not in r["chain"] and "not applied" not in r["chain"] and r["next"] == r["new"] \
        and re.search(r"CHAIN OK: base \S+ \+ %d patch\(es\) \S+ -> state dated %s" % (n, DATE), r["chain"])


def merged(r):
    return DUP not in r["new"]["patients"] and r["new"].get("merged") == {DUP: PRI} \
        and "Zulu Othername" in r["new"]["patients"][PRI]["aliases"]


m = day("merge", I, "merge")
ok("merge_in_new_state", merged(m), m["new"].get("merged"))
ok("merge_written_as_patch", is_patch(m), m["index"])
ok("merge_replays", replays(m, 2), m["chain"])
r = day("reset", I, "reset")
ok("reset_replays_as_patch", is_patch(r) and replays(r, 2), (r["index"], r["chain"]))
p = day("plain", I)
ok("plain_replays_as_patch", is_patch(p) and replays(p, 2), (p["index"], p["chain"]))


def stale(d):
    J(os.path.join(d, "state_chain.json"), s5)


b = day("badcopy", I, None, stale)
ok("badcopy_replays_as_patch", is_patch(b) and replays(b, 2), (b["index"], b["chain"]))
for name, tweak in (("nocopy", lambda d: os.remove(os.path.join(d, "state_chain.json"))), ("stale", stale)):
    r = day(name, I, "merge", tweak)
    ok(name + "_full_base", "State: FULL BASE" in r["index"] and "neither in/state.json nor in/state_chain.json has the sha256" in r["index"]
       and replays(r, 0) and merged(r), (r["index"], r["chain"]))


def nosha(d):
    c = os.path.join(d, "chain.txt")
    t = open(c).read()
    open(c, "w").write(re.sub(r", sha256=\w+", "", t))


for name, tweak in (("nosha", nosha), ("nochain", lambda d: os.remove(os.path.join(d, "chain.txt")))):
    r = day(name, I, "merge", tweak)
    ok(name + "_full_base", "State: FULL BASE" in r["index"] and "no CHAIN OK line with a sha256 in in/chain.txt" in r["index"]
       and replays(r, 0) and merged(r), (r["index"], r["chain"]))

# ======================================================================= M mutant, D the code before this change
MUT = os.path.join(W, "mutant", "idp", "idp")
shutil.copytree(I, MUT)
shutil.copytree(os.path.join(_REPO, "tools"), os.path.join(W, "mutant", "tools"))   # run.py finds tools/ beside idp/
src = open(os.path.join(MUT, "run.py"), encoding="utf-8").read()


def mutate(name, a, b):
    ok("m_%s_snippet_once" % name, src.count(a) == 1)
    open(os.path.join(MUT, "run.py"), "w", encoding="utf-8").write(src.replace(a, b))


mutate("copy_only", "for p in (st, drive_state.chain_copy(st)):", "for p in (drive_state.chain_copy(st),):")
r = day("mutant_copy_only", MUT, None, stale)
ok("m_copy_only_killed", not is_patch(r), r["index"])
mutate("edited_state", '"patch", base_p, ', '"patch", S.p("in", "state.json"), ')
r = day("mutant_run", MUT, "merge")
ok("m_edited_state_killed", is_patch(r) and "patch %s sha mismatch" % DATE in r["chain"] and r["next"] != r["new"], r["chain"])

ref = pinned_tree.BEFORE_PATCH_BASE
OLD = pinned_tree.extract(_REPO, ref, os.path.join(W, "before_tree"), paths=("idp/idp", "tools"))
if OLD:
    r = day("before_merge", OLD, "merge")
    ok("d_before_broken", merged(r) and is_patch(r) and "patch %s sha mismatch" % DATE in r["chain"] and r["next"] != r["new"], r["chain"])
    r = day("before_plain", OLD)

    def ops(x):   # the run's start time and the sha over it differ between two runs
        return [l for t in x["texts"] for l in t.splitlines() if not l.startswith("IDP-PATCH") and '"last_run_utc"' not in l]
    ok("d_plain_same_patch", ops(r) == ops(p) and ops(p), "the unedited day's patch differs")
else:
    print(pinned_tree.skip_note(ref, "d"))
print("PATCH BASE TESTS OK")
