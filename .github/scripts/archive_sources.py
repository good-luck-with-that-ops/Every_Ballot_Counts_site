#!/usr/bin/env python3
"""Send the government sources cited on the site to the Wayback Machine and record the dated copies.

Reads every link in the built data and pages, picks the .gov and .mil ones that have no copy on file yet, asks the
Internet Archive's Save Page Now to capture them, and writes assets/data/archive.json, which the site reads to show an
"archived" link beside each source. With --own it also re-saves this site's main pages and the newest opinion posts.
Needs IA_ACCESS_KEY and IA_SECRET_KEY (from archive.org/account/s3.php), stored as GitHub Actions secrets.
Only links that are already public on the site are ever sent.
"""
import argparse, datetime as dt, json, os, pathlib, re, sys, time, urllib.error, urllib.parse, urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--max", type=int, default=60, help="most pages to send in one run")
ap.add_argument("--own", action="store_true", help="also re-save our own pages and posts")
ap.add_argument("--dry-run", action="store_true")
A = ap.parse_args()
ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "assets/data/archive.json"
API = os.environ.get("SPN_BASE", "https://web.archive.org")
PAUSE = float(os.environ.get("SPN_PAUSE", "8"))
KEYS = (os.environ.get("IA_ACCESS_KEY", ""), os.environ.get("IA_SECRET_KEY", ""))
RETRY_DAYS, MAX_TRIES = 7, 4
STOP_AT = time.time() + 60 * float(os.environ.get("MAX_MINUTES", "60"))   # finish well inside the job's 90-minute limit
SITE = "https://everyballotcounts.io"
# Portals built on the fly: a capture saves an empty shell, so the record itself has to be cited instead.
SKIP = re.compile(r"usaspending\.gov|(^|[./])sam\.gov|fpds\.gov|regulations\.gov|/search\b|[?&](q|query|term|conditions)", re.I)

def links():
    """Every outside link on the site, newest timeline rows first."""
    seen, out = set(), []
    def add(text):
        for u in re.findall(r"https?://[^\s\"'<>\\|·;)\]}]+", text):
            u = u.rstrip(".,:").replace("&amp;", "&").split("#")[0]
            if u not in seen: seen.add(u); out.append(u)
    rows = json.loads((ROOT / "assets/data/timeline.json").read_text(encoding="utf-8"))["rows"]
    for pat in ("_data/home.yml", "case-files/*.html", "profiles/*.html", "_data/*.yml", "record/*.md", "record/*.html"):
        for f in sorted(ROOT.glob(pat)): add(f.read_text(encoding="utf-8", errors="ignore"))
    for r in sorted(rows, key=lambda r: r["d"], reverse=True): add(r.get("s", ""))
    return out

def is_gov(u):
    h = (urllib.parse.urlparse(u).hostname or "").lower()
    return bool(re.search(r"\.(gov|mil)$", h))

def call(path, data=None):
    req = urllib.request.Request(API + path, data=urllib.parse.urlencode(data).encode() if data else None,
        headers={"Accept": "application/json", "Authorization": "LOW %s:%s" % KEYS, "User-Agent": "everyballotcounts.io source archiver"})
    with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read().decode())

class Stop(Exception): pass

def save(url, fresh):
    """Returns (archived url, date) or raises ValueError with the archive's reason."""
    try: j = call("/save", {"url": url, "if_not_archived_within": fresh, "skip_first_archive": "1"})
    except urllib.error.HTTPError as e:
        if e.code in (401, 403): raise Stop("the archive refused the keys (HTTP %d)" % e.code)
        if e.code == 429: raise Stop("the archive asked us to slow down (HTTP 429)")
        raise ValueError("HTTP %d" % e.code)
    job = j.get("job_id")
    if not job: raise ValueError(j.get("status_ext") or j.get("message") or "no job id")
    for _ in range(30):
        time.sleep(min(PAUSE, 6))
        s = call("/save/status/" + job)
        if s.get("status") == "success":
            t = s["timestamp"]
            return "https://web.archive.org/web/%s/%s" % (t, s.get("original_url") or url), "%s-%s-%s" % (t[:4], t[4:6], t[6:8])
        if s.get("status") == "error": raise ValueError(s.get("status_ext") or "error")
    raise ValueError("timed out")

def main():
    db = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    copies, failed = db.get("copies", {}), db.get("failed", {})
    today = dt.date.today()
    def due(u):
        f = failed.get(u)
        return not f or (f["tries"] < MAX_TRIES and (today - dt.date.fromisoformat(f["last"])).days >= RETRY_DAYS)
    gov = [u for u in links() if is_gov(u)]
    todo = [(u, "3650d") for u in gov if u not in copies and not SKIP.search(u) and due(u)]
    # A source already saved by someone still gets one capture from us, close to the day we cited it.
    todo = [(u, "30d") for u, _ in todo][: A.max]
    if A.own:
        own = [SITE + p for p in ("/", "/tripwires/", "/case-files/", "/record/timeline/", "/record/phrase-trail/", "/record/registry/", "/corrections/", "/assets/data/timeline.json", "/assets/data/archive.json")]
        own += [SITE + "/case-files/" + f.stem + "/" for f in sorted(ROOT.glob("case-files/cf-*.html"))]
        own += [p["url"] for p in json.loads((ROOT / "assets/data/posts.json").read_text(encoding="utf-8"))["posts"][:3]]
        todo += [(u, "6d") for u in own]
    print("%d government links on the site, %d with a copy on file, sending %d" % (len(gov), sum(u in copies for u in gov), len(todo)))
    if A.dry_run: print("\n".join(u for u, _ in todo)); return 0
    if not all(KEYS): print("No archive.org keys set; nothing sent."); return 0
    ok = 0
    def write():
        OUT.write_text(json.dumps({"updated": today.isoformat(), "count": len(copies), "copies": dict(sorted(copies.items())), "failed": dict(sorted(failed.items()))}, ensure_ascii=False, indent=0), encoding="utf-8")
    for u, fresh in todo:
        if time.time() > STOP_AT: print("Out of time; the rest go next run."); break
        try:
            a, d = save(u, fresh); copies[u] = {"u": a, "d": d}; failed.pop(u, None); ok += 1; print("saved  ", u, flush=True)
        except Stop as e: print("STOPPED:", e); break
        except (ValueError, OSError, KeyError) as e:
            failed[u] = {"why": str(e)[:120], "last": today.isoformat(), "tries": failed.get(u, {}).get("tries", 0) + 1}; print("failed ", u, "|", e, flush=True)
        write()   # after every page, so a run that is cut short keeps what it saved
        time.sleep(PAUSE)
    print("done: %d saved, %d on file, %d failing" % (ok, len(copies), len(failed)))
    return 0

if __name__ == "__main__": sys.exit(main())
