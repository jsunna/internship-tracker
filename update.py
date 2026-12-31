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
    known, mine, pins = load(BOARDS, {}), [], []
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
                if b: add(b, True); mine.append(b); pins.append(boards.job_from_url(url, name))
                else: print("companies.txt: can't use", line.strip())
    own = {"|".join([b["sys"], *b["key"]]).lower() for b in mine}
    k = lambda b: "|".join([b["sys"], *b["key"]]).lower()
    for b in known.values(): b["own"] = k(b) in own
    # Workday only allows so many requests, so skip its boards that have never listed an engineering internship.
    use = [b for b in known.values() if b["sys"] != "workday" or k(b) in own or b.get("eng", 1)]
    # Your companies first, then boards that have gone unread the longest, then the ones with the most engineering internships.
    return known, [p for p in pins if p], sorted(use, key=lambda b: (k(b) not in own, b.get("read", ""), -b.get("eng", 0)))

def each(fn, items, minutes):
    """Run fn over items: Workday slowly and with a time limit, everything else quickly."""
    boards.WORKDAY.deadline = time.monotonic() + minutes * 60
    with ThreadPoolExecutor(3) as slow, ThreadPoolExecutor(24) as fast:
        fs = [(slow if x["sys"] == "workday" else fast).submit(safe, fn(x), x) for x in items]
        return [f.result() for f in fs]

def judge(j):
    """Turn a full posting into a tracker row, or return the reason it was skipped."""
    title, text = j["title"], j["text"] or ""
    if not title or not rules.title_ok(title): return "title"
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
    if "--if-needed" in sys.argv and load(JOBS, {}).get("updated", "")[:10] == TODAY: return print("already updated today")
    old = {j["id"]: j for j in load(JOBS, {}).get("jobs", [])}
    skip = load(SKIP, {}); skipped = skip.get("ids", {}) if skip.get("rules") == rules.RULES_VERSION else {}
    known, pins, bs = find_boards(); print(len(bs), "company boards")
    name = lambda b: "|".join([b["sys"], *b["key"]]).lower()
    ok, found, cand, full, still, fails, answered = set(), {}, [], [], set(), collections.Counter(), collections.Counter()

    def read(jobs, minutes):
        jobs = [j for j in jobs if j["id"] not in done]; done.update(j["id"] for j in jobs)
        cand.extend(jobs); full.extend(each(lambda j: boards.DETAIL.get(j["sys"], lambda x: x), jobs, minutes))

    def scan(some, minutes):
        """Read these boards' job lists, then the descriptions of anything new on them."""
        lists = each(lambda b: boards.LIST[b["sys"]], some, minutes); fresh = []
        for b, l in zip(some, lists):
            if not isinstance(l, list): fails[b["sys"], "not found" if l == "gone" else str(l)[:110]] += 1; continue
            b["read"] = TODAY; ok.add(name(b)); answered[b["sys"]] += 1
            for j in l:
                i = j["id"]; found[i] = j
                # already read under the current rules and still listed: open, no need to read it again
                if j["sys"] in boards.DETAIL and old.get(i, {}).get("v") == rules.RULES_VERSION: still.add(i)
                elif i in old or (i not in skipped and rules.title_ok(j["title"]) and (j["sys"] == "workday" or rules.in_us(j["country"], j["location"]))): fresh.append(j)
        read(fresh, minutes)

    # Workday allows few requests, so spend them in this order: jobs you named, your companies,
    # jobs already on the page, then other companies a few at a time.
    done = set()
    read(pins, 20)
    scan([b for b in bs if b["sys"] != "workday" or b["own"]], 35)
    read(sorted((dict(o, location="; ".join(o["location"]), country="", text=None) for i, o in old.items()
                 if i not in found and o["sys"] in boards.DETAIL), key=lambda o: o.get("checked", "")), 25)
    rest = [b for b in bs if b["sys"] == "workday" and not b["own"]]
    end = time.monotonic() + 40 * 60
    while rest and time.monotonic() < end and boards.WORKDAY.streak < 25:
        scan(rest[:10], max(1, (end - time.monotonic()) / 60)); rest = rest[10:]
    save(BOARDS, known)
    still -= done
    for (sy, e), n in fails.most_common(25): print("  no answer:", n, sy, e)
    print("  answered:", dict(answered)); print(len(ok), "boards answered;", len(found), "postings seen;", len(cand), "read;", len(still), "known and still listed")
    print(f"Workday: {boards.WORKDAY.asked} requests, {boards.WORKDAY.refused} refused, gap {boards.WORKDAY.gap:.1f}s, told to wait: {dict(boards.WORKDAY.waits)}")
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
