import re, time, datetime as dt
import requests
from bs4 import BeautifulSoup

UA = "JobsPortalCollector/0.1 (+https://github.com/darkhanseitkazin-spec/Jobs_portal; personal job-matching tool)"
S = requests.Session()
S.headers.update({"User-Agent": UA, "Accept-Language": "en"})

from urllib import robotparser
from urllib.parse import urlsplit
_ROBOTS = {}

def allowed(url):
    """Respect robots.txt: if the site disallows this path for our agent, we do not fetch it."""
    parts = urlsplit(url)
    host = parts.scheme + "://" + parts.netloc
    if host not in _ROBOTS:
        rp = robotparser.RobotFileParser()
        try:
            r = S.get(host + "/robots.txt", timeout=20)
            if r.status_code == 200 and "<html" not in r.text[:300].lower():
                rp.parse(r.text.splitlines())
            else:
                rp = None
        except Exception:
            rp = None
        _ROBOTS[host] = rp
    rp = _ROBOTS[host]
    return True if rp is None else rp.can_fetch(UA, url)

def get(url, **kw):
    """Polite GET: one request per second, 3 tries, robots.txt respected."""
    if not allowed(url):
        raise RuntimeError("robots.txt disallows " + url)
    last = None
    for i in range(3):
        try:
            time.sleep(1.0)
            r = S.get(url, timeout=40, **kw)
            if r.status_code == 200:
                return r
            last = "HTTP %s" % r.status_code
            if r.status_code in (401, 403, 404):
                break
        except Exception as e:  # noqa
            last = repr(e)[:200]
        time.sleep(3 * (i + 1))
    raise RuntimeError("GET failed %s: %s" % (url, last))

def text_of(html):
    return re.sub(r"\s+", " ", BeautifulSoup(html or "", "html.parser").get_text(" ")).strip()

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
DATE_RE = re.compile(
    r"(\d{1,2})(?:st|nd|rd|th)?[\s\-/.,]+([A-Za-z]{3,9})[a-z]*[\s\-/.,]+(20\d{2}|\d{2})\b"
    r"|([A-Za-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d{2})")

def parse_date(s):
    """First date like '12-Jan-2027' / 'January 12, 2027' / '2027-01-12' / '01/12/2027' -> ISO or ''."""
    s = s or ""
    m = re.search(r"(20\d{2})-(\d{2})-(\d{2})", s)
    if m:
        return m.group(0)
    for m in DATE_RE.finditer(s):
        if m.group(1):
            d, mon, y = m.group(1), m.group(2), m.group(3)
        else:
            mon, d, y = m.group(4), m.group(5), m.group(6)
        if len(y) == 2:
            y = "20" + y
        k = MONTHS.get(mon[:3].lower())
        if k:
            try:
                return dt.date(int(y), k, int(d)).isoformat()
            except ValueError:
                pass
    return ""

DEADLINE_WORDS = r"deadline|before|no later|not later|\bby\b|until|submitted|delivered|closing|extended to"
NOT_DEADLINE = r"commenc|start|begin|effective|duration|expected|signed|dated|published|issued|birth"

def find_deadline(text, today=None):
    """Date that follows a deadline-like word in the same sentence.

    Returns the latest such date, also when it is already past (the caller drops expired
    notices); '' if none is found or the date is implausible (> 150 days ahead, > 200 back).
    A date introduced by a start/commencement word is never a deadline.
    """
    today = today or dt.date.today()
    text = text or ""
    best = None
    prev_end = 0
    for m in DATE_RE.finditer(text):
        lo = max(prev_end, m.start() - 110)
        ctx = text[lo:m.start()]
        prev_end = m.end()
        cut = max(ctx.rfind(". "), ctx.rfind(";"), ctx.rfind("\n"))
        if cut >= 0:
            ctx = ctx[cut + 1:]
        ctx = ctx.lower()
        if not re.search(DEADLINE_WORDS, ctx) or re.search(NOT_DEADLINE, ctx):
            continue
        iso = parse_date(m.group(0))
        if not iso:
            continue
        d = dt.date.fromisoformat(iso)
        if -200 <= (d - today).days <= 150 and (best is None or d > best):
            best = d
    return best.isoformat() if best else ""

def scope_from(text):
    t = (text or "").lower()
    if re.search(r"nationals? only|for nationals|national consultant|local consultant|national individual", t):
        return "national"
    if re.search(r"\binternational\b", t):
        return "intl"
    return "unknown"

def item(**kw):
    base = dict(id="", kind="A", org="", title="", country="", scope="unknown", level="",
                deadline="", posted="", project="", req="", url="")
    base.update(kw)
    for k in ("title", "org", "country", "project"):
        base[k] = re.sub(r"\s+", " ", str(base[k] or "")).strip()[:200]
    base["req"] = re.sub(r"\s+", " ", str(base["req"] or "")).strip()[:1500]
    return base
