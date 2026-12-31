"""Decides, from a posting's own text, which tab a job goes in and who can apply."""
import html, re

RULES_VERSION = 6
GRAD_YEAR = 2030          # you graduate May 2030

I = re.I
INTERN = re.compile(r"\bintern(ship)?s?\b|\bco-?op\b|summer (student|scholar|analyst|associate)|student (engineer|trainee)", I)
BAD_TITLE = re.compile(
    r"software|firmware|full.?stack|front.?end|back.?end|web dev|data (scien|analy|engineer|center op)|machine learning|\bA\.?I\b|\bML\b|"
    r"cyber|information (tech|security|systems)|\bIT\b|devops|cloud|network|financ|account|audit|\btax\b|treasury|legal|\blaw\b|paralegal|market|"
    r"\bsales\b|human resources|\bHR\b|recruit|talent|communicat|public relations|graphic|\bUX\b|\bUI\b|nurs|clinical|pharmacy|physician|patient|"
    r"journalis|editorial|policy|procure|supply chain|logistics|buyer|business|econom|quant|trading|investment|real estate|insurance|actuar|"
    r"product manage|electrical|electronic|\bRF\b|FPGA|ASIC|silicon|circuit|analog|\bVLSI\b|\bSoC\b|embedded|photonic|civil|geotech|transportation eng|"
    r"architect(?!ural materials)|education program|outreach|culinary|retail|hospitality|teacher", I)
OUR_TITLE = re.compile(r"mechanical|\bmaterials? (?:sci|eng|&|and|test|process)|metallurg|aerospace|chemical|composite|polymer", I)
GRAD_TITLE = re.compile(
    r"\bPh\.?D\b|doctoral|master'?s|\bMBA\b|\bMS\b|graduate (intern|student|research)|post-?doc", I)
ENG_TITLE = re.compile(
    r"engine|material|mechanic|aero|chem|process|manufactur|thermal|structur|propuls|metallurg|polymer|composite|ceramic|coating|corrosion|"
    r"\bR ?& ?D\b|research|develop|\blab|technical|\btest|quality|operations|production|plant|product|design|hardware|robot|vehicle|flight|space|"
    r"energy|nuclear|batter|\bcell\b|failure|reliab|weld|additive|HVAC|fluid|\bCAD\b|science|STEM|undergrad|^\W*(summer )?(2027 )?(summer )?intern(ship)?\W*(summer)?\W*(2027)?\W*$", I)

FIELDS = [  # order here does not matter: position in the posting does
    ("Materials", r"materials?[ -]?(?:science|sci\b|engineering|&|and engineering)|metallurg\w*|polymer\w*|ceramics?|(?<!raw )(?<!construction )(?<!related )\bmaterials\b(?=\s*(?:,|/|\)|;|or\b|and\b|&|$|engineer))"),
    ("Mechanical", r"\bmechanical\b(?! (?:aptitude|system|component|assembl|draw|abilit|device|equipment))|\bmech\. ?e|\bMechE\b"),
    ("Aerospace", r"\baerospace\b(?! (?:industry|company|and defense|& defense|sector|products|parts))|aeronautic\w*|astronautic\w*"),
    ("Chemical", r"\bchemical\b(?! (?:safety|handling|process|plant|industry|product|compan|exposure|hazard))|\bChem\.? ?E\b"),
    ("Electrical", r"\belectrical\b|\belectronics?\b|mechatronic\w*"),
    ("Computer science", r"computer (?:science|engineering)|software engineering|information (?:systems|technology)"),
    ("Industrial", r"\bindustrial\b(?! (?:setting|environment|safety))"),
    ("Manufacturing", r"\bmanufacturing (?:engineering|technology)|\bmanufacturing\b(?=\s*(?:,|or\b))"),
    ("Civil", r"\bcivil\b(?! rights)|\bstructural engineering"),
    ("Systems", r"\bsystems engineering"),
    ("Biomedical", r"\bbio-?(?:medical|engineering|logical engineering)"),
    ("Chemistry", r"\bchemistry\b"),
    ("Physics", r"\bphysics\b"),
    ("Nuclear", r"\bnuclear\b(?= eng|\s*,)"),
    ("Business", r"\bbusiness\b(?= admin| manage|,)|\baccounting\b|\bfinance\b|\bmarketing\b|\beconomics\b"),
]
FIELDS = [(n, re.compile(p, I)) for n, p in FIELDS]
DEGREE = re.compile(r"\bdegree|\bmajor|\bpursuing|bachelor|\bB\.?S\.?\b|undergraduate|\benrolled|field of study|disciplines?\b|\bstud(?:y|ying|ent)\b|coursework in|program in|standing in|4-year|roles for", I)
ANY_ENG = re.compile(r"engineering|\bSTEM\b|technical (?:field|discipline|degree)", I)

MATERIALS_WORK = re.compile(r"material|metallurg|composite|polymer|ceramic|coating|corrosion|alloy|resin|weld|failure analysis", I)
MECH_WORK = re.compile(r"mechanic|thermal|hvac|\bcad\b|\bstructur|machin|tooling|vehicle|turbo|piping|fluid", I)
OTHER_WORK = re.compile(r"aero|flight|propuls|avionic|spacecraft|\bchem|systems? engineer", I)


def to_text(s):
    s = html.unescape(html.unescape(s or ""))
    s = re.sub(r"(?i)<br\s*/?>|</(?:p|li|div|h\d|tr|ul|ol)>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u2013", "-").replace("\u2014", "-").replace("\xa0", " ")
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t\r]+", " ", s)).strip()


def segments(text):
    out = []
    for line in text.split("\n"):
        out += re.split(r"(?<=[a-z\)]{2}[.!?;]) +(?=[A-Z])", line.strip())
    return [x.strip() for x in out if x.strip()]


def majors(text):
    """Fields named where the posting talks about degrees, in the order it names them."""
    seg, found, quote, generic = segments(text), [], "", False
    for i, s in enumerate(seg):
        if not DEGREE.search(s) or re.search(r"equal opportunity|protected veteran|tuition|company|interface with|work(?:ing)? with|leader in|our (?:world-class )?teams?\b|leading universit", s, I):
            continue
        block = s
        if s.endswith(":"):                       # a list of majors follows
            block += " " + ", ".join(x for x in seg[i + 1:i + 9] if len(x) < 70)
        hits = sorted((m.start(), n) for n, p in FIELDS for m in [p.search(block)] if m)
        generic = generic or bool(ANY_ENG.search(block))
        if hits:
            quote = quote or block
            found += [n for _, n in hits if n not in found]
    return found, quote[:220], generic


def choose_tab(title, found, generic, text=""):
    """Returns (tab, reason) or (None, reason) when the job isn't for these majors."""
    f = set(found)
    if not f and not generic and re.search(r"engineer", title, I): generic = True
    mat, mech, ac = "Materials" in f, "Mechanical" in f, f & {"Aerospace", "Chemical"}
    t_mat, t_mech, t_oth = (bool(r.search(title)) for r in (MATERIALS_WORK, MECH_WORK, OTHER_WORK))
    if not f:
        if t_oth: return "other", "No majors listed; sorted by title"
        if t_mat and not t_mech: return "materials", "No majors listed; sorted by title"
        if t_mech and not t_mat: return "mechanical", "No majors listed; sorted by title"
        if generic: return "other", "Open to engineering majors in general"
        return None, "no engineering major found"
    if not (mat or mech or ac):
        if t_mat and f & {"Chemistry", "Physics"}: return "materials", "Materials work; asks for " + ", ".join(found)
        if re.search(r"(?:BS|B\.S\.|MS|degree|major\w*|pursuing|studying)[^.\n]{0,30}\b(?:in|any) (?:an? )?engineering\b", text): return "other", "Open to engineering majors in general"
        return None, "asks for other majors"
    if t_oth: return "other", "Aerospace, chemical or systems role"
    if mat and t_mat and not t_mech: return "materials", "Materials work, and lists materials"
    if mech and t_mech and not t_mat: return "mechanical", "Mechanical work, and lists mechanical"
    if mat and not mech and not (ac and found.index("Materials") > min(found.index(x) for x in ac)):
        return "materials", "Lists materials, not mechanical"
    if mech and not mat and not (ac and found.index("Mechanical") > min(found.index(x) for x in ac)):
        return "mechanical", "Lists mechanical, not materials"
    if ac and not mat and not mech: return "other", "Lists aerospace or chemical"
    return "other", "Several majors fit"


FRESH = re.compile(r"\bfreshm[ae]n\b|\bfirst[- ]year (?:student|undergrad|college)|all (?:class|grade) (?:years|levels)|(?:rising|incoming) sophomores?|"
                   r"completed (?:at least )?(?:one|1|their first|your first|first) (?:\(1\) )?(?:year|academic year|semester)|sophomore (?:standing |status |student )?(?:by|in) (?:the )?fall", I)
NOT_FRESH = re.compile(r"(?:\bno|\bnot|excluding|except) (?:open to )?freshm[ae]n|completed (?:your |their )?freshman and sophomore|beyond freshman|completion of (?:your |their )?(?:sophomore|junior)", I)
_Y = r"(?:sophomore|junior|senior)"
UPPER = re.compile(
    r"\bsophomores\b|\bjuniors\b|"
    rf"\b(?:rising|current|college|undergraduate|academic|minimum of|at least) (?:a )?{_Y}\b(?! (?:engineer|leader|staff|manage|scientist))|"
    rf"\b{_Y}(?:s|'s)?(?:[- ]level)? (?:standing|status|year|student|class|credit|in college|or above|or higher)|\b(?:sophomore|junior)[- ]level\b(?! (?:engineer|staff|employee))|"
    rf"\b{_Y}s?(?:\s*(?:,|/|-|\bor\b|\band\b|&)\s*(?:or |and |a |rising )*)(?:sophomore|junior|senior|graduate|grad|post-grad)s?\b|"
    r"\b(?:second|third|fourth|2nd|3rd|4th|final)(?: or (?:third|fourth|3rd|4th))?[- ]year (?:student|undergrad|of|in|engineering)|\bpenultimate year|"
    r"completed (?:at least |a minimum of )?(?:two|three|2|3|sophomore|junior)(?: \(\d\))? ?(?:years?|full|academic|undergrad)|completion of (?:at least )?(?:your |their )?(?:two|sophomore|junior|2) ?(?:year|\b)|"
    r"\b(?:4[5-9]|[5-9]\d)\+? (?:or more )?(?:semester |completed |college |academic )?credit", I)


def level(title, text):
    """Returns (level, the sentence that decided it). fresh = freshmen can apply, any = undergrad with no year given,
    upper = asks for sophomores or above, grad = not for undergrads."""
    if re.search(r"(?<!under)(?<!under-)\bgraduate\b", title, I) and not re.search(r"undergrad", title, I): return "grad", title
    segs = segments(title + "\n" + text)
    for s in segs:
        if FRESH.search(s) and not NOT_FRESH.search(s): return "fresh", s[:220]
    prefer = ""
    for s in segs:
        if not (UPPER.search(s) or NOT_FRESH.search(s)): continue
        if re.search(r"prefer|ideal|a plus", s, I): prefer = prefer or s[:220]
        else: return "upper", s[:220]
    for s in segs:
        if not re.search(r"graduat", s, I): continue
        yrs = [int(y) for y in re.findall(r"\b(20[23]\d)\b", s)]
        if not yrs: continue
        if re.search(r"or later|or after|\bafter\b|or beyond|no (?:earlier|sooner)|not (?:before|earlier)|at the earliest", s, I): return "any", s[:220]
        if max(yrs) >= GRAD_YEAR: return "fresh", s[:220]
        if not re.search(r"prefer", s, I): return "upper", s[:220]
        prefer = prefer or s[:220]
    t = title + "\n" + text
    if re.search(r"master'?s|\bPh\.?D|graduate (?:student|degree|program)", t, I) and not re.search(r"bachelor|undergrad|\bB\.?S\.?(?:\b|/)|\bBA\b|college student|four[- ]year|4-year", t, I): return "grad", ""
    return "any", prefer


LEVEL_LABEL = {"fresh": "Freshmen can apply", "any": "Undergrad, year not stated", "upper": "Sophomore or above"}


def is_summer27(title, text, posted):
    """True only when the posting points at summer 2027."""
    t = title
    if re.search(r"\b20(2[0-6]|2[89]|3\d)\b", t) and "2027" not in t: return False
    if re.search(r"\b(fall|spring|winter|autumn|january|year[- ]round|off[- ]?cycle)\b", t, I) and not re.search(r"summer", t, I): return False
    if re.search(r"july?\s*-\s*dec|aug\w*\s*-\s*dec|jan\w*\s*-\s*(?:may|june?)", t, I): return False
    both = t + "\n" + text
    if re.search(r"summer[^.\n]{0,25}2027|2027[^.\n]{0,25}summer|(?:may|june)[^.\n]{0,12}2027", both, I): return True
    for x in segments(both):         # "sophomore by Fall 2027" is about class year, not when the job happens
        if re.search(r"(fall|spring|winter)[^.\n]{0,12}(2026|2027)", x, I) and not re.search(r"sophomore|junior|senior|student|graduat|enroll|summer", x, I): return False
    if re.search(r"summer[^.\n]{0,12}2026", both, I): return False
    recent = bool(posted) and posted >= "2026-07-15"
    return recent and ("2027" in t or bool(re.search(r"\bsummer\b", both, I)))


def title_ok(title):
    return bool(INTERN.search(title) and ENG_TITLE.search(title) and not GRAD_TITLE.search(title)
                and (not BAD_TITLE.search(title) or OUR_TITLE.search(title)))


STATES = "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC PR".split()
STATE_NAMES = "Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming"


def in_us(country, loc):
    if country: return bool(re.match(r"(US|USA|United States.*)$", country.strip(), I))
    if re.search(r"\bUSA?\b|United States|" + STATE_NAMES, loc or ""): return True
    return bool(re.search(r"(?:,|-|\b)\s*(?:" + "|".join(STATES) + r")\b", loc or ""))


def clean_loc(s):
    s = (s or "").strip()
    m = re.match(r"USA?-([A-Z]{2})-([A-Z .']+?)(?:-|\s~|$)", s)
    if m: return f"{m[2].strip().title()}, {m[1]}"
    return re.sub(r",? *(?:United States of America|United States|USA)$", "", s).strip(" ,-") or s
