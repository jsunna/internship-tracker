import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import rules as r

def tab(title, text):
    f, _, g = r.majors(text); return r.choose_tab(title, f, g, text)[0]

class T(unittest.TestCase):
    def test_tabs(self):
        for title, text, want in [
            ("Materials Intern", "Pursuing a degree in Materials Science or Chemistry.", "materials"),
            ("Molten Salt Blanket Engineer Intern", "Pursuing a bachelor's degree in chemistry, chemical engineering, nuclear engineering, or materials science.", "other"),
            ("Mechanical Engineering Intern", "Working toward a BS in Mechanical Engineering or Aerospace Engineering.", "mechanical"),
            ("Manufacturing Engineer Intern", "Pursuing a degree in Mechanical, Industrial or Manufacturing Engineering", "mechanical"),
            ("Quality Intern", "Majors:\nMaterials Science\nMetallurgy", "materials"),
            ("Systems Engineer Intern", "Pursuing a degree in Mechanical, Electrical or Aerospace Engineering.", "other"),
            ("Engineering Intern", "Pursuing a degree in Mechanical, Materials, or Chemical Engineering.", "other"),
            ("Engineering Intern", "Pursuing a bachelor's degree in an engineering field.", "other"),
            ("Process Engineering Intern", "Enrolled in a Chemical Engineering program.", "other"),
            ("Hardware Test Intern", "Pursuing a degree in Electrical Engineering or related STEM degree.", None),
            ("Systems Engineer Intern", "Pursuing a degree in Computer Science.", None)]:
            with self.subTest(title=title, text=text): self.assertEqual(tab(title, text), want)
    def test_level(self):
        for text, want in [
            ("Open to freshmen, sophomores and juniors pursuing a bachelor's.", "fresh"), ("Rising sophomores welcome. Bachelor's.", "fresh"),
            ("Must graduate December 2027 or later. Bachelor's degree in progress.", "any"), ("Graduating between December 2027 and June 2029.", "upper"),
            ("Expected graduation between 2028 and 2030.", "fresh"), ("Must be a current junior or senior in a bachelor's program.", "upper"),
            ("Completed at least 60 credit hours toward a bachelor's.", "upper"), ("Pursuing a bachelor's. You will work with senior engineers and junior staff.", "any"),
            ("Pursuing a Master's or PhD.", "grad"), ("Bachelor's. You will work 40 to 50 hours a week.", "any"),
            ("Bachelor's. Learn from senior leadership and senior mechanical engineers and staff.", "any"), ("Bachelor's in Materials (juniors/seniors preferred).", "any"),
            ("Open to: Sophomores, Juniors, Seniors", "upper"), ("Enrolled in a bachelor's program (sophomore standing or above)", "upper"), ("3rd or 4th year undergraduate student", "upper"),
            ("Junior or Senior student studying for a Bachelor of Science", "upper"), ("Completed at least two years of undergraduate coursework.", "upper"), ("Sophomore or Junior level status", "upper"),
            ("You're currently a senior or graduate student in mechanical", "upper"), ("Pursuing a bachelor's or master's degree.", "any")]:
            with self.subTest(text=text): self.assertEqual(r.level("Intern", text)[0], want)
    def test_real_postings_once_missed(self):
        t = "Engineering Summer Intern\nCurrently pursuing a Bachelor of Science (BS) degree from an accredited four-year university\nCandidate shall be a college Sophomore student by Fall 2027."
        n = "Trident General Engineering Intern"
        self.assertTrue(r.is_summer27(n, t, "2026-12-10")); self.assertEqual(r.level(n, t)[0], "fresh"); self.assertEqual(tab(n, t), "other")
        t = "Working toward a BS or MS in engineering, life or physical science field such as Chemistry, Biology. We offer a wide range of roles for Chemical, Mechanical and Biomedical Engineering."
        self.assertEqual(tab("R&D Scientist/Engineer Intern", t), "other")
    def test_season(self):
        self.assertTrue(r.is_summer27("Engineer Intern (Summer 2027)", "", ""))
        self.assertTrue(r.is_summer27("Engineer Intern", "This summer you will", "2026-10-01"))
        self.assertFalse(r.is_summer27("Engineer Intern", "This summer you will", "2026-02-01"))
        self.assertFalse(r.is_summer27("Fall 2027 Engineer Co-op", "", "2026-12-01"))
        self.assertFalse(r.is_summer27("Engineer Intern Summer 2026", "", "2026-12-01"))
    def test_titles(self):
        for t in ["Materials Engineering Intern", "Mechanical Engineer Co-op", "R&D Intern", "Trident General Engineering Intern", "Internal Combustion Engine Intern", "Electrical/Mechanical Engineering Intern"]: self.assertTrue(r.title_ok(t), t)
        for t in ["Software Engineer Intern", "Internal Quality Engineer", "Finance Intern", "PhD Materials Intern", "International Process Engineer"]: self.assertFalse(r.title_ok(t), t)
    def test_places(self):
        self.assertEqual(r.clean_loc("US-AZ-TUCSON-M10 ~ 3360 E Hemisphere Loop ~ BLDG M10"), "Tucson, AZ")
        self.assertTrue(r.in_us("", "Somerville, MA")); self.assertFalse(r.in_us("", "Berlin, Germany")); self.assertFalse(r.in_us("de", "x")); self.assertTrue(r.in_us("us", "x"))

if __name__ == "__main__": unittest.main()
