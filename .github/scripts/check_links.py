#!/usr/bin/env python3
"""Weekly: is each government source still up, and has a PDF been swapped at the same address?

Writes .github/data/link_report.md (what vanished or changed) and .github/data/link_state.json (what was seen).
A refusal (403, 429, 5xx, timeout) counts as "couldn't check", never as "gone". Changes are only detected for PDFs,
by comparing the file with the one seen last time; web pages change too often in ways that don't matter.
"""
import datetime as dt, hashlib, json, os, pathlib, sys, time, urllib.error, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).parent)); sys.argv = sys.argv[:1]
import archive_sources as S
D = S.ROOT / ".github/data"; D.mkdir(parents=True, exist_ok=True)
SP = D / "link_state.json"; state = json.loads(SP.read_text()) if SP.exists() else {}
copies = json.loads(S.OUT.read_text(encoding="utf-8")).get("copies", {}) if S.OUT.exists() else {}
today, gone, swapped, unsure, n = dt.date.today().isoformat(), [], [], 0, 0
for u in [u for u in S.links() if S.is_gov(u) and not S.SKIP.search(u)]:
    n += 1; st = state.setdefault(u, {})
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (compatible; everyballotcounts.io link check)"}), timeout=40) as r:
            body = r.read(40_000_000) if "pdf" in (r.headers.get("Content-Type") or "").lower() else b""
        if body:
            h = hashlib.sha256(body).hexdigest()
            if st.get("sha") and st["sha"] != h: swapped.append(u)
            st["sha"] = h
        st.update(ok=today); st.pop("miss", None)
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            st["miss"] = st.get("miss", 0) + 1
            if st["miss"] >= 2: gone.append(u)          # two misses in a row, so a bad night isn't a takedown
        else: unsure += 1
    except Exception: unsure += 1
    time.sleep(float(os.environ.get("CHECK_PAUSE", "1")))
def line(u): return "- %s%s" % (u, (" ([archived %s](%s))" % (copies[u]["d"], copies[u]["u"])) if u in copies else " (no archived copy)")
out = ["# Source check, " + today, "", "%d government links checked. %d gone, %d PDFs changed at the same address, %d refused or timed out." % (n, len(gone), len(swapped), unsure), ""]
for t, l in (("Gone", gone), ("Changed at the same address", swapped)):
    if l: out += ["## " + t, ""] + [line(u) for u in l] + [""]
(D / "link_report.md").write_text("\n".join(out), encoding="utf-8"); SP.write_text(json.dumps(state, indent=0, sort_keys=True)); print("\n".join(out))
