#!/usr/bin/env python3
"""State persistence: finalize today's state, pack it into email-sized text parts, verify what was sent, unpack tomorrow.

  state_io.py finalize <state_matched.json> <synth.py> <census.json> <as_today.json|MISSING> <today ISO> <state_new.json>
  state_io.py pack <state_new.json> <parts_dir> [maxchars=25000]      -> part1.txt .. partN.txt (+ manifest.json)
  state_io.py verify-part <parts_dir> <n> <message_id>                -> 'state part n MATCH' or MISMATCH
  state_io.py unpack <raw_dir_or_files...> <state.json>               -> rebuilds state.json from the RAW results of every part
The email body of part n is the file content verbatim; the first line is the header 'IDP-STATE <date> part n/N sha256=<full text hash>'.
"""
import sys, os, re, json, glob, base64, hashlib, email, datetime as dt
from email import policy
sys.path.insert(0, os.path.dirname(__file__))
from common import jload, jdump, iso_from_ddmm, strip_doses  # OVERLAY_6 4a
from validate_synth import load_synth, ABX_RE, PEND_RE
from state_merge import keep_links


DAYBLOCK_RE = re.compile(r"(?=(?:^|\s)\d{2}/\d{2}(?:\s+sources?\b|\s*:))")
CARRY_CAP = 400    # per patient: conclusions no source will repeat back to me tomorrow
PURGE_DAYS = 14     # days with no ward row and no AS list row before the record is deleted
AS_HISTORY_DAYS = 3     # AS list snapshots kept for the delta baseline (see finalize)
EARLIER_TAG = "[earlier] "
EARLIER_END = " [/earlier]"
KEEP_DAYS = 2           # day-blocks kept verbatim in each narrative log
OLD_SENTENCE_CAP = 200  # chars kept from each older day-block
EARLIER_CAP = 700       # hard ceiling on the whole compacted history, oldest dropped first


def compact_log(text):
    """Keep the last KEEP_DAYS day-blocks verbatim; compress everything older into a
    bounded [earlier] preamble.

    The narrative logs are append-only and grew every morning without limit, which is what
    made the nightly state email so large. Capping the preamble is what makes the log
    plateau instead of merely growing more slowly. The load-bearing facts (issues,
    abx_history, micro, pendings_state) live in separate structured fields and are NOT
    touched here; this only trims prose that earlier runs have already consumed.
    """
    if not text:
        return text
    # Peel off a preamble an earlier run wrote. The closing marker makes this exact:
    # the preamble itself contains dates, so a regex boundary would be ambiguous.
    prior = ""
    if text.startswith(EARLIER_TAG) and EARLIER_END in text:
        prior, text = text[len(EARLIER_TAG):].split(EARLIER_END, 1)
        prior, text = prior.strip(), text.strip()

    parts = [p.strip() for p in DAYBLOCK_RE.split(text) if p and p.strip()]
    if len(parts) <= KEEP_DAYS and not prior:
        return text
    old, recent = parts[:-KEEP_DAYS], parts[-KEEP_DAYS:]

    squeezed = [prior] if prior else []
    for blk in old:
        first = re.split(r"(?<=[.;])\s+", blk)[0].strip()
        if first:
            squeezed.append(first[:OLD_SENTENCE_CAP].rstrip(" ,;"))
    hist = " ".join(s for s in squeezed if s)
    if len(hist) > EARLIER_CAP:                 # drop the oldest, keep a clean sentence edge
        hist = hist[len(hist) - EARLIER_CAP:]
        cut = hist.find(". ")
        hist = ("... " + hist[cut + 2:]) if cut != -1 else ("... " + hist)
    hist = hist.strip()
    if not hist:
        return " ".join(recent).strip()
    return (EARLIER_TAG + hist + EARLIER_END + " " + " ".join(recent)).strip()


def signed_off_open(rec):
    """Chris 16.12.2026: a signed-off record still followed off the ID list (match.py: signed_off set, not gone and not
    closed by a readmission). Its archive note, and so its Register leaving entry, wait until it is gone from every
    patient source; it is never purged meanwhile."""
    return bool(rec.get("signed_off")) and not rec.get("so_gone") and not rec.get("superseded_by")


def finalize(state_p, synth_p, census_p, as_p, today, out_p):
    state = jload(state_p); mod = load_synth(synth_p); census = jload(census_p)
    as_today = jload(as_p) if as_p and as_p.upper() != "MISSING" and os.path.exists(as_p) else None
    y = int(today[:4])
    for c in census["patients"]:
        pid = c["pid"]; e = mod.SYNTH[pid]; rec = state["patients"][pid]
        rec.pop("archive_note_sent", None)  # OVERLAY_7: on the census again, the next departure gets a note
        rec["archived"] = None; rec["archived_reason"] = ""
        rec.pop("removed_at", None)   # 10.12.2026: back on the list: the next removal gets its own questions
        rec.pop("signed_off", None); rec.pop("so_gone", None)   # 16.12.2026: on the list again, no longer signed off
        for _e in ("handoff", "as", "email", "roster"):
            rec.pop("asked_" + _e, None); rec.pop("asked_" + _e + "_on", None); rec.pop("asked_" + _e + "_ev", None)
        rec.pop("asked_email_seen", None); rec.pop("asked_email_part", None)
        keep = {k: e[k] for k in e}
        keep.update({"_room": c["room"], "_group": c["group"], "_fellow": c.get("fellow", ""), "_tags": c.get("tags", []), "_date": today})
        # Chris 17.12.2026 (Feed WA, schema 8): the synthesis WA lines, so the tab is rebuilt from the state each run;
        # an underscore key: idp10 base carries FIELDS only, and the off-list slimming below drops it
        keep["_wa"] = [x for x in (getattr(mod, "WA", {}) or {}).get(pid) or [] if isinstance(x, str)]
        import idp9; keep.update(idp9.pooled_fields(e, rec.get("synth"), today))  # OVERLAY_9 AD2
        # The ward handoff docs are cumulative: every morning they hand back the whole
        # admission narrative. Carrying my own copy of it was duplicating a source I
        # re-read anyway. log_im is dropped outright; log_id survives only as a short
        # capped "carry" holding conclusions no source will repeat back to me tomorrow
        # (reconciliations, contradictions I already settled). The non-recoverable facts
        # -- how long a culture has been outstanding, when a drug actually started --
        # live in pendings_state and abx_history and are untouched.
        keep.pop("log_im", None)
        carry = (keep.pop("carry", "") or "").strip() or (keep.pop("log_id", "") or "")
        keep.pop("log_id", None)
        if carry:
            carry = compact_log(carry)
            if len(carry) > CARRY_CAP:
                cut = carry.rfind(". ", 0, CARRY_CAP)
                carry = carry[:cut + 1] if cut > 120 else carry[:CARRY_CAP].rstrip() + "..."
        keep["carry"] = carry
        rec["synth"] = keep
        old = {p["item"]: p for p in rec.get("pendings_state", [])}
        newp = []
        for pe in e["pendings"]:
            m = PEND_RE.match(pe)
            if not m: continue
            item = m.group("item"); since = iso_from_ddmm(m.group("date"), y) or today
            prev = old.get(item)
            newp.append({"item": item, "since": prev["since"] if prev else since, "gate": m.group("gate") or ""})
        rec["pendings_state"] = newp
        hist = {h["drug"]: h for h in rec.get("abx_history", [])}
        for blk, lines in [(i.get("dx", "")[:40], i.get("abx", [])) for i in e["issues"]] + [("abx_other", e["abx_other"])]:
            for ab in lines:
                m = ABX_RE.match(ab)
                if not m: continue
                hist[m.group("drug")] = {"drug": m.group("drug"), "line": strip_doses(ab), "issue": blk, "last": today}
        rec["abx_history"] = list(hist.values())
    # Chris 17.12.2026 (Feed Off List, schema 8): today's SIGNED_OFF lines of the census off-list entries (the Recap's
    # 'Not on the ID list' block), dated, replaced every run; idp11 reads them only when dated today
    so = getattr(mod, "SIGNED_OFF", {}) or {}
    state["off_list"] = {"date": today, "lines": {o["pid"]: so[o["pid"]] for o in census.get("cs_id_offlist") or []
                                                  if isinstance(o, dict) and isinstance(so.get(o.get("pid")), str)}}
    # A departing patient gets ONE archive note, on the first morning they are absent from
    # every source. Chris seals the AMS row block from it by hand, so it has to stand alone:
    # the daily handout is a mid-stream snapshot and was never written to close a case.
    notes = []
    for pid, rec in state["patients"].items():
        if pid in {c["pid"] for c in census["patients"]} or rec.get("archive_note_sent") or signed_off_open(rec) \
                or (rec.get("archived_reason") or "").startswith(("ID consult in a handoff", "AS list standing therapy")) \
                or rec.get("dup_of"):  # OVERLAY_6 4e: a merged duplicate gets no note of its own
            continue
        sy = rec.get("synth", {}) or {}
        L = ["ARCHIVE  %s  %s  (MRN %s)" % (sy.get("_room", "?"), rec["name"], rec.get("mrn") or "?"),
             "  first seen by ID %s, last seen %s   (hospital admission date is in the one-liner)"
             % (rec.get("first_seen", "?"), rec.get("last_seen", "?")),
             "  " + (sy.get("one_liner") or "no one-liner on file")]
        if sy.get("issues"):
            L.append("  PROBLEMS")
            for i in sy["issues"]:
                L.append("    - " + i.get("dx", ""))
        if rec.get("abx_history"):
            L.append("  ANTIMICROBIAL COURSE")
            for h in rec["abx_history"]:
                L.append("    - " + h["line"])
        if sy.get("micro"):
            L.append("  MICRO")
            for m in sy["micro"]:
                L.append("    - " + m)
        if rec.get("pendings_state"):
            L.append("  STILL OUTSTANDING AT DEPARTURE")
            for pe in rec["pendings_state"]:
                L.append("    - %s (since %s)%s" % (pe["item"], pe["since"],
                                                    " -> " + pe["gate"] if pe.get("gate") else ""))
        if sy.get("carry"):
            L.append("  NOTE  " + sy["carry"])
        notes.append(strip_doses("\n".join(L)))  # OVERLAY_6 4a
        rec["archive_note_sent"] = today
    outdir = os.path.dirname(os.path.abspath(out_p))
    open(os.path.join(outdir, "archive_notes.txt"), "w", encoding="utf-8").write(
        ("\n\n".join(notes) + "\n") if notes else "")
    print("archive notes: %d patient(s) left the service today" % len(notes))

    # Purge patients who have gone quiet. Their history is not mine to hold: it goes onto
    # the AMS sheet by hand and it is in the emails already sent. A readmission inside the
    # window simply starts a fresh record, which is what the AMS archive is for.
    on_census = {c["pid"] for c in census["patients"]}
    cutoff = (dt.date.fromisoformat(today) - dt.timedelta(days=PURGE_DAYS)).isoformat()
    purged = [pid for pid, rec in state["patients"].items()
              if pid not in on_census and (rec.get("last_seen") or "9999") < cutoff
              and not (rec.get("archive_note_sent") and not rec.get("dup_of")) and not signed_off_open(rec)]  # OVERLAY_10 register first
    for pid in purged:
        print("purged %s %s (last seen %s)" % (pid, state["patients"][pid]["name"][:30],
                                               state["patients"][pid].get("last_seen")))
        keep_links(state, pid)
        del state["patients"][pid]
    if purged:
        print("purged %d discharged record(s); history lives on the AMS sheet and in sent emails" % len(purged))
    # Overlay 4 (05.10.2026): off-list records keep only what P3 needs, so the state stays small.
    SLIM = {"_room", "_group", "_fellow", "_tags", "_date", "name", "one_liner", "micro", "micro_recap", "pendings", "updates"}
    for pid, rec in state["patients"].items():
        if pid not in on_census and isinstance(rec.get("synth"), dict):
            # a signed-off record keeps its final ID plan (Chris 16.12.2026: its SIGNED_OFF line is the final ID plan)
            sy = {k: v for k, v in rec["synth"].items() if k in SLIM or (k == "id_plan" and signed_off_open(rec))}
            sy["updates"] = (sy.get("updates") or [])[-3:]
            rec["synth"] = sy

    if as_today:
        snap = {"list_date": as_today.get("list_date"), "patients": [
            dict({k: p.get(k) for k in ("mrn", "name", "room", "group", "drugs", "standing_drugs", "once_only")},
                 # Chris 16.12.2026: yesterday's once-only orders for the repeat test (match.as_repeated reads only those
                 # from yesterday) when in/as_yday.json is absent; standing orders are left out to keep the state small
                 orders=[{k: o.get(k) for k in ("drug", "once", "valid_from", "order_no")} for o in (p.get("orders") or []) if isinstance(o, dict) and o.get("once")])
            for p in as_today["patients"]]}
        state["as_snapshot"] = snap
        # as_history (14.09.2026): the last AS_HISTORY_DAYS lists, so that a delta can be
        # taken against the last list whose delta report was actually SENT, not merely the
        # last one consumed. A day with no AS list, or a run that built but never sent,
        # then rolls into the next report instead of silently disappearing.
        hist = [h for h in (state.get("as_history") or []) if h.get("list_date") != snap["list_date"]]
        hist.append(snap)
        hist.sort(key=lambda h: h.get("list_date") or "")
        state["as_history"] = hist[-AS_HISTORY_DAYS:]
    obs = state.get("observations", []) + [o for o in getattr(mod, "OBSERVATIONS", []) if isinstance(o, dict)]
    state["observations"] = obs[-20:]
    state["date"] = today; state.pop("_census_pids", None)
    jdump(state, out_p)
    print("state finalized: %d patients (%d active), %d bytes" % (len(state["patients"]), sum(1 for p in state["patients"].values() if p.get("active")), os.path.getsize(out_p)))


def _compact_text(obj):
    """Overlay 4: valid JSON, one patient / AS list / observation per line, compact separators."""
    C = dict(ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    out = ["{"]; keys = sorted(obj)
    for i, k in enumerate(keys):
        v = obj[k]; end = "," if i < len(keys) - 1 else ""
        if k == "patients" and isinstance(v, dict) and v:
            out.append(json.dumps(k) + ":{"); pk = sorted(v)
            for j, p in enumerate(pk):
                out.append(json.dumps(p) + ":" + json.dumps(v[p], **C) + ("," if j < len(pk) - 1 else ""))
            out.append("}" + end)
        elif k in ("as_history", "observations") and isinstance(v, list) and v:
            out.append(json.dumps(k) + ":[")
            for j, x in enumerate(v):
                out.append(json.dumps(x, **C) + ("," if j < len(v) - 1 else ""))
            out.append("]" + end)
        else:
            out.append(json.dumps(k) + ":" + json.dumps(v, **C) + end)
    out.append("}")
    return "\n".join(out)


def pack(state_p, pdir, maxc=25000):
    os.makedirs(pdir, exist_ok=True)
    for f in glob.glob(os.path.join(pdir, "part*.txt")): os.remove(f)
    obj = jload(state_p); date = obj.get("date")
    text = _compact_text(obj)
    full_sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    lines = text.split("\n"); chunks, cur, size = [], [], 0
    for ln in lines:
        if size + len(ln) + 1 > maxc - 120 and cur:
            chunks.append(cur); cur, size = [], 0
        cur.append(ln); size += len(ln) + 1
    if cur: chunks.append(cur)
    N = len(chunks); man = []
    for i, ch in enumerate(chunks, 1):
        body = "IDP-STATE %s part %d/%d sha256=%s\n" % (date, i, N, full_sha) + "\n".join(ch) + "\n"
        p = os.path.join(pdir, "part%d.txt" % i); open(p, "w", encoding="utf-8").write(body)
        man.append({"n": i, "chars": len(body), "sha256": hashlib.sha256(norm(body).encode()).hexdigest(),
                    "subject": "IDP State %s (part %d/%d)" % (date, i, N)})
        print("state part %d/%d: %d chars, subject '%s'" % (i, N, len(body), man[-1]["subject"]))
    json.dump({"date": date, "n": N, "full_sha256": full_sha, "parts": man}, open(os.path.join(pdir, "manifest.json"), "w"), indent=1)


def norm(t):
    return "\n".join(l.rstrip() for l in t.replace("\r\n", "\n").split("\n")).strip() + "\n"


def norm_part(t):
    """Undo mail-transport damage on ONE state part without touching indentation.

    pack() splits on line boundaries, so the leading whitespace of a part's first
    line is real payload (the state is JSON at indent=1). norm() calls .strip(),
    which eats that indentation and also appends a newline per part, so joining
    norm()ed parts can never reproduce the packed text and the sha256 check fails
    every time. Only CRLF and trailing whitespace are transport artefacts.
    """
    t = t.replace("\r\n", "\n")
    t = "\n".join(l.rstrip() for l in t.split("\n"))
    return t[:-1] if t.endswith("\n") else t


def raw_to_msg(obj):
    raw = obj["raw"]; b = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    return email.message_from_bytes(b, policy=policy.default)


def plain_body(msg):
    for p in msg.walk():
        if p.get_content_type() == "text/plain":
            return p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "replace")
    return ""


def verify_part(pdir, n, mid):
    from verify_part import find_raw
    obj = find_raw(mid)
    if not obj: print("state part %d MISMATCH (no RAW result for %s)" % (n, mid)); return 1
    msg = raw_to_msg(obj)
    local = open(os.path.join(pdir, "part%d.txt" % n), encoding="utf-8").read()
    got = plain_body(msg)
    if norm(got) == norm(local): print("state part %d MATCH (%d chars)" % (n, len(got))); return 0
    a, b = norm(got).split("\n"), norm(local).split("\n")
    k = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
    print("state part %d MISMATCH at line %d: got %r expected %r" % (n, k + 1, a[k][:60] if k < len(a) else "", b[k][:60] if k < len(b) else "")); return 1


def unpack(inputs, out_p):
    files = []
    for x in inputs:
        files += glob.glob(os.path.join(x, "*")) if os.path.isdir(x) else [x]
    parts = {}
    for f in files:
        try:
            txt = open(f, encoding="utf-8").read(); obj = json.loads(txt[txt.find("{"):txt.rfind("}") + 1])
            body = plain_body(raw_to_msg(obj)) if "raw" in obj else obj.get("plaintext_body") or obj.get("body") or ""
        except Exception:
            continue
        m = re.match(r"\s*IDP-STATE (\S+) part (\d+)/(\d+) sha256=([0-9a-f]{64})", body)
        if not m: continue
        date, n, N, sha = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)
        parts.setdefault((date, N, sha), {})[n] = body.split("\n", 1)[1]
    if not parts: print("unpack: no IDP-STATE bodies found"); return 1
    key = max(parts, key=lambda k: k[0]); date, N, sha = key
    have = parts[key]
    if set(have) != set(range(1, N + 1)):
        print("unpack: state %s incomplete: have parts %s of %d" % (date, sorted(have), N)); return 1
    text = "\n".join(norm_part(have[i]) for i in range(1, N + 1))
    got = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if got != sha:
        # tolerate a lost trailing newline only
        if hashlib.sha256((text + "\n").encode("utf-8")).hexdigest() != sha:
            print("unpack: sha256 mismatch for state %s (got %s, expected %s)" % (date, got[:12], sha[:12])); return 1
    obj = json.loads(text); jdump(obj, out_p)
    print("unpacked state dated %s: %d patients -> %s" % (obj.get("date"), len(obj.get("patients", {})), out_p)); return 0


if __name__ == "__main__":
    cmd = sys.argv[1]; a = sys.argv[2:]
    if cmd == "finalize": finalize(*a)
    elif cmd == "pack": pack(a[0], a[1], int(a[2]) if len(a) > 2 else 25000)
    elif cmd == "verify-part": sys.exit(verify_part(a[0], int(a[1]), a[2]))
    elif cmd == "unpack": sys.exit(unpack(a[:-1], a[-1]))
    else: print(__doc__)
