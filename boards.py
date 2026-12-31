"""Readers for the public job board systems most employers use. Each returns the same simple shape."""
import collections, json, re, threading, time
from urllib.parse import quote
import requests
from rules import INTERN, to_text, title_ok

_l = threading.local()
HEAD = {"User-Agent": "internship-tracker (personal, runs once a day)", "Accept": "application/json"}


class Gone(Exception): "The posting no longer exists."
class Unreachable(Exception): "Could not tell: network problem or refusal."


class Pace:
    """Workday limits how fast one visitor may ask. Stay slow, and pause for everyone when told to."""
    def __init__(self, gap): self.gap, self.next, self.lock = gap, 0.0, threading.Lock(); self.deadline = None; self.asked = self.refused = self.streak = 0; self.waits = collections.Counter()
    def wait(self):
        with self.lock:
            t = max(time.monotonic(), self.next)
            if self.deadline and t > self.deadline: raise Unreachable("ran out of time tonight")
            # Once it starts refusing, take the hint: stop for the night rather than keep knocking.
            if self.streak >= 25: raise Unreachable("left for another night")
            self.next = t + self.gap; self.asked += 1
        time.sleep(max(0, t - time.monotonic()))
    def slow_down(self, r):
        self.waits[r.headers.get("Retry-After", "none given")] += 1
        try: secs = min(int(r.headers.get("Retry-After", 60)), 300)
        except ValueError: secs = 60
        with self.lock:
            now = time.monotonic(); self.refused += 1; self.streak += 1
            if self.next < now + secs / 2: self.gap = min(self.gap * 1.3, 4.0)
            self.next = max(self.next, now + secs)

WORKDAY = Pace(1.2)


def get(url, body=None):
    wd = ".myworkday" in url
    s = getattr(_l, "s", None)
    if s is None: s = _l.s = requests.Session(); s.headers.update(HEAD)
    err = None
    for n in range(4 if wd else 3):
        if wd: WORKDAY.wait()
        try:
            r = s.post(url, json=body, timeout=25) if body is not None else s.get(url, timeout=25)
            if r.status_code in (404, 410): raise Gone(url)
            if wd and r.status_code == 429: err = "HTTP 429"; WORKDAY.slow_down(r); continue
            if wd: WORKDAY.streak = 0
            if r.status_code == 429 or r.status_code >= 500:
                err = f"HTTP {r.status_code}"; time.sleep(2 * (n + 1)); continue
            if r.status_code != 200: raise Unreachable(f"HTTP {r.status_code} {r.text[:80]!r}")
            return r.json()
        except (requests.RequestException, ValueError) as e:
            err = type(e).__name__; time.sleep(1 + n)
    raise Unreachable(err)


def day(v):
    if isinstance(v, (int, float)): return time.strftime("%Y-%m-%d", time.gmtime(v / 1000 if v > 1e11 else v))
    return (v or "")[:10]


def job(b, ref, title, url, loc, posted, country="", text=None):
    return dict(id="|".join([b["sys"], *b["key"], str(ref)]).lower(), sys=b["sys"], key=b["key"], ref=str(ref), company=b["name"],
                title=title.strip(), url=url, location=loc or "", posted=day(posted), country=country or "", text=text)


# ---- systems whose list already includes full descriptions
def greenhouse(b):
    d = get(f"https://boards-api.greenhouse.io/v1/boards/{b['key'][0]}/jobs?content=true")
    return [job(b, j["id"], j["title"], j["absolute_url"], (j.get("location") or {}).get("name"), j.get("first_published") or j.get("updated_at"),
                text=to_text(j.get("content"))) for j in d["jobs"]]

def lever(b):
    out = []
    for j in get(f"https://api.lever.co/v0/postings/{b['key'][0]}?mode=json"):
        c = j.get("categories") or {}
        text = "\n".join([j.get("descriptionPlain") or ""] + [l["text"] + "\n" + to_text(l["content"]) for l in j.get("lists", [])] + [j.get("additionalPlain") or ""])
        out.append(job(b, j["id"], j["text"], j["hostedUrl"], "; ".join(c.get("allLocations") or [c.get("location") or ""]), j.get("createdAt"), j.get("country"), to_text(text)))
    return out

def ashby(b):
    out = []
    for j in get(f"https://api.ashbyhq.com/posting-api/job-board/{b['key'][0]}").get("jobs", []):
        if j.get("isListed") is False: continue
        a = ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry") or ""
        out.append(job(b, j["id"], j["title"], j["jobUrl"], j.get("location"), j.get("publishedAt"), a, to_text(j.get("descriptionHtml") or j.get("descriptionPlain"))))
    return out


# ---- systems that need one request per posting for the description
def workday(b):
    t, wd, site = b["key"]; base = f"https://{t}.{wd}.myworkdayjobs.com"; seen = {}
    for q in ("engineering intern summer 2027",):
        for off in (0, 20):
            ps = get(f"{base}/wday/cxs/{t}/{site}/jobs", {"appliedFacets": {}, "limit": 20, "offset": off, "searchText": q}).get("jobPostings") or []
            for p in ps:
                if p.get("title") and p.get("externalPath"):
                    seen[p["externalPath"]] = job(b, p["externalPath"], p["title"], f"{base}/{site}{p['externalPath']}", p.get("locationsText"), "")
            if len(ps) < 20 or not any(title_ok(p.get("title") or "") for p in ps): break
        if not any(INTERN.search(j["title"]) for j in seen.values()): break      # no interns here, don't keep asking
    return list(seen.values())

def workday_detail(j):
    t, wd, site = j["key"]
    d = get(f"https://{t}.{wd}.myworkdayjobs.com/wday/cxs/{t}/{site}{j['ref']}")["jobPostingInfo"]
    if d.get("posted") is False or d.get("canApply") is False: raise Gone(j["url"])
    locs = [d.get("location") or ""] + (d.get("additionalLocations") or [])
    return dict(j, title=d["title"], text=to_text(d.get("jobDescription")), posted=day(d.get("startDate")), location="; ".join(locs), country=(d.get("country") or {}).get("descriptor") or "")

def smart(b):
    out, c = [], b["key"][0]
    for q in ("intern", "co-op"):
        for off in (0, 100):
            d = get(f"https://api.smartrecruiters.com/v1/companies/{c}/postings?q={q}&limit=100&offset={off}")
            for p in d["content"]:
                l = p.get("location") or {}
                out.append(job(b, p["id"], p["name"], f"https://jobs.smartrecruiters.com/{c}/{p['id']}", l.get("fullLocation") or l.get("city"), p.get("releasedDate"), l.get("country")))
            if off + 100 >= d.get("totalFound", 0): break
    return list({j["id"]: j for j in out}.values())

def smart_detail(j):
    d = get(f"https://api.smartrecruiters.com/v1/companies/{j['key'][0]}/postings/{j['ref']}")
    if d.get("active") is False: raise Gone(j["url"])
    sec = (d.get("jobAd") or {}).get("sections") or {}
    return dict(j, text=to_text("\n".join((sec.get(k) or {}).get("text") or "" for k in ("jobDescription", "qualifications", "additionalInformation"))))

def oracle(b):
    host, site = b["key"]; out = {}
    for q in ("intern engineer", "internship"):
        d = get(f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations"
                f"&finder=findReqs;siteNumber={site},keyword={quote(chr(34) + q + chr(34))},limit=100,sortBy=RELEVANCY")
        for i in d.get("items", []):
            for p in i.get("requisitionList") or []:
                out[p["Id"]] = job(b, p["Id"], p["Title"], f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{p['Id']}", p.get("PrimaryLocation"), p.get("PostedDate"), p.get("PrimaryLocationCountry"))
    return list(out.values())

def oracle_detail(j):
    host, site = j["key"]
    it = get(f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder=ById;Id=%22{j['ref']}%22,siteNumber={site}").get("items") or []
    if not it: raise Gone(j["url"])
    d = it[0]
    return dict(j, title=d["Title"], country=d.get("PrimaryLocationCountry") or j["country"], text=to_text("\n".join(d.get(k) or "" for k in ("ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr"))),
                posted=day(d.get("ExternalPostedStartDate")) or j["posted"])


LIST = dict(greenhouse=greenhouse, lever=lever, ashby=ashby, workday=workday, smart=smart, oracle=oracle)
DETAIL = dict(workday=workday_detail, smart=smart_detail, oracle=oracle_detail)

PATTERNS = dict(
    workday=r"https?://([\w-]+)\.(wd\d+)\.myworkday(?:jobs|site)\.com/(?:recruiting/[\w-]+/)?(?:[a-z]{2}-[A-Z]{2}/)?([\w-]+)",
    greenhouse=r"greenhouse\.io/(?:embed/job_app\?(?:.*&)?for=)?(?!embed)([\w-]+)", lever=r"jobs\.lever\.co/([\w.-]+)", ashby=r"jobs\.ashbyhq\.com/([^/?]+)",
    smart=r"jobs\.smartrecruiters\.com/([\w-]+)", oracle=r"https?://([\w.-]+\.oraclecloud\.com)/hcmUI/CandidateExperience/[\w-]+/sites/([\w-]+)")

def board_from_url(url, name):
    for sys, p in PATTERNS.items():
        m = re.search(p, url or "")
        if m: return dict(sys=sys, key=list(m.groups()), name=name)


def job_from_url(url, name):
    """A link to one particular Workday posting, so it can be checked directly every night."""
    b = board_from_url(url, name); m = re.search(r"(/job/.+_[\w-]+)$", url or "")
    if b and b["sys"] == "workday" and m: return job(b, m[1], name, url, "", "")
