"""Diagnostic source: fetch a page and save what it looks like, so a parser can be written for it."""
import re, pathlib
from bs4 import BeautifulSoup
from .common import S, allowed

def collect(src):
    out = pathlib.Path(__file__).resolve().parent.parent / "data" / "debug"
    out.mkdir(parents=True, exist_ok=True)
    lines = ["url: " + src["url"], "robots_allowed: %s" % allowed(src["url"])]
    try:
        if not allowed(src["url"]):
            raise RuntimeError("robots.txt disallows")
        r = S.get(src["url"], timeout=40)
        html = r.text
        soup = BeautifulSoup(html, "html.parser")
        lines += ["status: %s" % r.status_code, "final_url: " + r.url, "length: %d" % len(html),
                  "title: " + (soup.title.get_text(" ").strip()[:120] if soup.title else "")]
        for sel in ["tr.data-row", "a.jobTitle-link", "li.job-tile", "div.job-tile", "a[href*='/job/']", "a[href*='jobdetail']",
                    "a[href*='requisition']", "table tr", "article", "li", "script[src]"]:
            lines.append("count %s: %d" % (sel, len(soup.select(sel))))
        hrefs = []
        for a in soup.find_all("a", href=True):
            h = a["href"]
            if re.search(r"job|vacan|requisition|career|notice|csrn|opportunit", h, re.I) and h not in hrefs:
                hrefs.append(h)
        lines.append("job-like hrefs (%d): " % len(hrefs) + " | ".join(hrefs[:25]))
        m = re.search(r"<li[^>]*job-tile|<tr[^>]*data-row|/job/", html)
        if m:
            lines.append("--- html around first job marker ---")
            lines.append(re.sub(r"\s+", " ", html[max(0, m.start() - 300):m.start() + 3800]))
        lines.append("pagination: " + " | ".join(sorted({a["href"] for a in soup.find_all("a", href=True) if re.search(r"startrow|/go/.+/\\d+/\\d+/", a["href"])})[:12]))
        lines.append("--- body text start ---")
        lines.append(re.sub(r"\s+", " ", soup.get_text(" "))[:1500])
        srcs = [s.get("src", "") for s in soup.find_all("script", src=True)][:12]
        lines.append("scripts: " + " | ".join(srcs))
    except Exception as e:
        lines.append("error: " + repr(e)[:300])
    (out / (src["id"] + ".txt")).write_text("\n".join(lines), encoding="utf8")
    return []
