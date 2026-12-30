"""Nightly run: find jobs, read each description, sort into tabs, recheck open/closed. Writes site/jobs.json."""
import collections, datetime as dt, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo
import boards, rules

HERE = os.path.dirname(os.path.abspath(__file__))
JOBS, BOARDS, SKIP, EXTRA = (os.path.join(HERE, p) for p in ("site/jobs.json", "data/boards.json", "data/skipped.json", "companies.txt"))
LISTINGS = "https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/.github/scripts/listings.json"
now = dt.datetime.now(ZoneInfo("America/New_York")); TODAY = now.date().isoformat()


def load(p, d):
    try:
        with open(p) as f: return json.load(f)
    except FileNotFoundError: return d

def save(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w") as f: json.dump(d, f, indent=0, ensure_ascii=False, sort_keys=True)
    os.replace(p + ".tmp", p)

def find_boards():
    """Company boards seen in the community list, plus any you add to companies.txt. Remembered between runs."""
    known, mine = load(BOARDS, {}), []
    def add(b, own=False):
        if not b: return
        k = "|".join([b["sys"], *b["key"]]).lower()
        if own or k not in known: known[k] = dict(b, read=known.get(k, {}).get("read", ""))
    try:
        eng = collections.Counter()
        for x in boards.get(LISTINGS):
            b = boards.board_from_url(x["url"], x["company_name"]); add(b)
            if b and rules.title_ok(x["title"]): eng["|".join([b["sys"], *b["key"]]).lower()] += 1
        for k, b in known.items(): b["eng"] = eng[k]
    except (boards.Gone, boards.Unreachable) as e: print("community list unavailable, using saved boards:", e)
    with open(EXTRA) as f:
        for line in f:
            if line.strip() and not line.startswith("#"):
                name, url = (x.strip() for x in line.split("|", 1)); b = boards.board_from_url(url, name)
                if b: add(b, True); mine.append(b)
                else: print("companies.txt: can't use", line.strip())
    own = {"|".join([b["sys"], *b["key"]]).lower() for b in mine}
    k = lambda b: "|".join([b["sys"], *b["key"]]).lower()
    for b in known.values(): b["own"] = k(b) in own
    # Workday only allows so many requests, so skip its boards that have never listed an engineering internship.
    use = [b for b in known.values() if b["sys"] != "workday" or k(b) in own or b.get("eng", 1)]
    # Your companies first, then boards that have gone unread the longest, then the ones with the most engineering internships.
    return known, sorted(use, key=lambda b: (k(b) not in own, b.get("read", ""), -b.get("eng", 0)))

def each(fn, items, minutes, cap=None):
    """Run fn over items: Workday slowly and with a time limit, everything else quickly."""
    boards.WORKDAY.deadline, boards.WORKDAY.cap, boards.WORKDAY.streak = time.monotonic() + minutes * 60, cap, 0
    with ThreadPoolExecutor(3) as slow, ThreadPoolExecutor(24) as fast:
        fs = [(slow if x["sys"] == "workday" else fast).submit(safe, fn(x), x) for x in items]
        return [f.result() for f in fs]

def judge(j):
    """Turn a full posting into a tracker row, or return the reason it was skipped."""
    title, text = j["title"], j["text"] or ""
    if not rules.title_ok(title): return "title"
    if not rules.in_us(j["country"], j["location"]): return "not in the US"
    if not rules.is_summer27(title, text, j["posted"]): return "not summer 2027"
    if "law school" in text: return "law internship"
    lv, lv_why = rules.level(title, text)
    if lv == "grad": return "graduate students only"
    found, quote, generic = rules.majors(text)
    tab, why = rules.choose_tab(title, found, generic, text)
    if not tab: return why
    locs = list(dict.fromkeys(rules.clean_loc(x) for x in j["location"].split(";") if x.strip()))
    return dict(id=j["id"], sys=j["sys"], key=j["key"], ref=j["ref"], company=j["company"], title=title, url=j["url"], location=locs, posted=j["posted"],
                level=lv, level_why=lv_why, majors=found, why=why, quote=quote, tab=tab, v=rules.RULES_VERSION)

def safe(fn, *a):
    try: return fn(*a)
    except boards.Gone: return "gone"
    except Exception as e: return e if isinstance(e, boards.Unreachable) else boards.Unreachable(repr(e))

def main():
    old = {j["id"]: j for j in load(JOBS, {}).get("jobs", [])}
    skip = load(SKIP, {}); skipped = skip.get("ids", {}) if skip.get("rules") == rules.RULES_VERSION else {}
    known, bs = find_boards(); print(len(bs), "company boards")
    lists = each(lambda b: boards.LIST[b["sys"]], bs, 45, cap=150)
    for b, l in zip(bs, lists):
        if isinstance(l, list): b["read"] = TODAY
    save(BOARDS, known)
    ok = {"|".join([b["sys"], *b["key"]]).lower() for b, l in zip(bs, lists) if isinstance(l, list)}
    fails = collections.Counter((b["sys"], "not found" if l == "gone" else str(l)[:110]) for b, l in zip(bs, lists) if not isinstance(l, list))
    for (sy, e), n in fails.most_common(25): print("  no answer:", n, sy, e)
    print("  answered:", dict(collections.Counter(b["sys"] for b, l in zip(bs, lists) if isinstance(l, list))))
    found = {j["id"]: j for l in lists if isinstance(l, list) for j in l}
    print(len(ok), "boards answered;", len(found), "postings seen")
    cand = [j for i, j in found.items() if i in old or (i not in skipped and rules.title_ok(j["title"])
            and (j["sys"] == "workday" or rules.in_us(j["country"], j["location"])))]
    # tracked jobs missing from a search still get checked directly
    cand += [dict(o, location="; ".join(o["location"]), country="", text=None) for i, o in old.items() if i not in found and o["sys"] in boards.DETAIL]
    # already read under the current rules and still listed: open, no need to read it again
    still = {j["id"] for j in cand if j["id"] in found and j["sys"] in boards.DETAIL and old.get(j["id"], {}).get("v") == rules.RULES_VERSION}
    cand = [j for j in cand if j["id"] not in still]
    print(len(cand), "postings to read;", len(still), "known and still listed")
    full = each(lambda j: boards.DETAIL.get(j["sys"], lambda x: x), cand, 60)
    print(f"Workday: {boards.WORKDAY.asked} requests, {boards.WORKDAY.refused} refused, gap {boards.WORKDAY.gap:.1f}s")
    new, why, unknown = {i: dict(old[i], status="open", closed=None, checked=TODAY) for i in still}, collections.Counter(), 0
    for c, f in zip(cand, full):
        i, o = c["id"], old.get(c["id"])
        if isinstance(f, Exception):
            unknown += 1
            if o: new[i] = dict(o)                      # can't tell tonight: keep last known status
        elif f == "gone":
            if o: new[i] = dict(o, status="closed", closed=o.get("closed") or TODAY, checked=TODAY)
        else:
            r = judge(f)
            if isinstance(r, str):
                why[r] += 1; skipped[i] = TODAY
            else:
                new[i] = dict(r, status="open", closed=None, checked=TODAY, found=(o or {}).get("found", TODAY)); why["kept"] += 1
    for i, o in old.items():                             # list-type boards: missing from the full list means closed
        if i not in new and i not in found and o["sys"] not in boards.DETAIL:
            if "|".join([o["sys"], *o["key"]]).lower() in ok: new[i] = dict(o, status="closed", closed=o.get("closed") or TODAY, checked=TODAY)
            else: new[i] = dict(o)
    cutoff = (now.date() - dt.timedelta(days=45)).isoformat()
    skipped = {i: d for i, d in skipped.items() if d >= cutoff}
    print("results:", dict(why), "| couldn't read:", unknown)
    if not ok: sys.exit("No job board answered, so nothing was changed.")
    jobs = sorted(new.values(), key=lambda j: (j["posted"], j["id"]), reverse=True)
    save(JOBS, dict(updated=now.isoformat(timespec="minutes"), boards=len(bs), answered=len(ok), jobs=jobs))
    save(SKIP, dict(rules=rules.RULES_VERSION, ids=skipped))
    print(collections.Counter((j["tab"], j["status"]) for j in jobs))

if __name__ == "__main__": main()
