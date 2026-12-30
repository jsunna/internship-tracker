"""Runs the whole nightly job twice against pretend job boards shaped like the real ones."""
import json, os, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import boards, update

WD = "https://acme.wd5.myworkdayjobs.com/Jobs/job/x"
def world(night):
    def get(url, body=None):
        if "listings.json" in url: return [dict(url=WD, company_name="Acme", title="Engineer Intern"), dict(url="https://jobs.lever.co/fuse/1", title="Engineer Intern", company_name="Fuse"),
            dict(url="https://job-boards.greenhouse.io/rock/jobs/1", title="Engineer Intern", company_name="Rock"), dict(url="https://ora.fa.ocs.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX/job/1", title="Engineer Intern", company_name="Ora"),
            dict(url="https://jobs.smartrecruiters.com/Smart/1", title="Engineer Intern", company_name="Smart"), dict(url="https://jobs.ashbyhq.com/ash/1", title="Engineer Intern", company_name="Ash")]
        if url.endswith("/jobs") and body is not None and "acme" in url:
            ps = [dict(title="Mechanical Engineer Intern (Summer 2027)", externalPath="/job/A/m_1", locationsText="2 Locations"), dict(title="Accountant", externalPath="/job/A/a_2")]
            return dict(jobPostings=ps if night == 1 else ps[1:])
        if "acme" in url and "m_1" in url:
            if night == 2: raise boards.Gone(url)
            return dict(jobPostingInfo=dict(title="Mechanical Engineer Intern (Summer 2027)", jobDescription="<ul><li>Pursuing a Bachelor&#39;s in Mechanical Engineering</li><li>Open to freshmen</li></ul>",
                location="US-AZ-TUCSON-M10 ~ x", additionalLocations=["Andover, MA"], startDate="2026-12-10", country=dict(descriptor="United States of America"), canApply=True, posted=True))
        if "lever" in url:
            if night == 2: raise boards.Unreachable("HTTP 403")
            return [dict(id="L1", text="Materials Test Intern", hostedUrl="https://jobs.lever.co/fuse/L1", createdAt=1792668903791, country="US", categories=dict(allLocations=["Devens, MA"]),
                descriptionPlain="Join us in summer 2027.", lists=[dict(text="You have:", content="<li>Pursuing a degree in Materials Science</li>")], additionalPlain="")]
        if "greenhouse" in url:
            return dict(jobs=[] if night == 2 else [dict(id=5, title="Systems Engineer Intern", absolute_url="https://x.co/5", location=dict(name="Long Beach, CA"), first_published="2026-11-02T10:00:00-05:00",
                content="&lt;p&gt;Summer 2027. Pursuing a degree in Aerospace or Mechanical Engineering.&lt;/p&gt;")])
        if "ashby" in url: return dict(jobs=[dict(id="z", title="Hardware Test Intern", jobUrl="https://a.co/z", location="San Francisco, CA", publishedAt="2026-12-01T00:00:00Z", descriptionPlain="Summer 2027. Studying computer science.")])
        if "Details" in url: return dict(items=[dict(Title="Process Engineer Intern", ExternalPostedStartDate="2026-09-17T20:17:17+00:00", ExternalDescriptionStr="Summer 2027", ExternalQualificationsStr="<li>Pursuing a bachelor's in chemical engineering</li>")])
        if "recruitingCEJobRequisitions" in url: return dict(items=[dict(requisitionList=[dict(Id="9", Title="Process Engineer Intern", PostedDate="2026-09-17", PrimaryLocation="Houston, TX, United States", PrimaryLocationCountry="US")])])
        if url.endswith("/postings/7"): return dict(active=True, jobAd=dict(sections=dict(jobDescription=dict(text="Summer 2027"), qualifications=dict(text="Junior or senior pursuing a BS in materials science"))))
        if "smartrecruiters" in url: return dict(totalFound=1, content=[dict(id="7", name="Materials Intern", releasedDate="2026-12-01T00:00:00Z", location=dict(fullLocation="Mentor, OH, United States", country="us"))])
        raise boards.Gone(url)
    return get

class T(unittest.TestCase):
    def test_two_nights(self):
        d = tempfile.mkdtemp(); p = lambda n: os.path.join(d, n); open(p("c"), "w").close()
        with mock.patch.multiple(update, JOBS=p("j"), BOARDS=p("b"), SKIP=p("s"), EXTRA=p("c")):
            runs = []
            for n in (1, 2):
                with mock.patch.object(boards, "get", world(n)): update.main()
                runs.append({j["company"]: j for j in json.load(open(p("j")))["jobs"]})
        a, b = runs
        self.assertEqual({k: (v["tab"], v["level"], v["status"]) for k, v in a.items()}, dict(Acme=("mechanical", "fresh", "open"), Fuse=("materials", "any", "open"),
            Rock=("other", "any", "open"), Ora=("other", "any", "open"), Smart=("materials", "upper", "open")))
        self.assertEqual((a["Acme"]["location"], a["Acme"]["posted"]), (["Tucson, AZ", "Andover, MA"], "2026-12-10"))
        self.assertEqual({k: v["status"] for k, v in b.items()}, dict(Acme="closed", Fuse="open", Rock="closed", Ora="open", Smart="open"))

if __name__ == "__main__": unittest.main()
