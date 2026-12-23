"""SAP SuccessFactors career sites (UNIDO, EBRD, ...): HTML table of jobs, 25 per page."""
import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from .common import get, parse_date, scope_from, item

def _page_url(base, start):
    if not start:
        return base
    if "/go/" in base:
        return base.rstrip("/") + "/%d/" % start
    return base + ("&" if "?" in base else "?") + "startrow=%d" % start

def collect(src):
    out, seen, base = [], set(), src["url"]
    for start in range(0, 600, 25):
        html = get(_page_url(base, start)).text
        soup = BeautifulSoup(html, "html.parser")
        rows = soup.select("tr.data-row") or soup.select("li.job-tile")
        is_deadline = bool(soup.find(string=re.compile("deadline|closing", re.I)))
        new = 0
        for tr in rows:
            a = tr.select_one("a.jobTitle-link") or tr.find("a", href=re.compile(r"/job/"))
            if not a:
                continue
            url = urljoin(base, a.get("href", ""))
            m = re.search(r"/(\d{6,})/?$", url)
            jid = src["id"] + "-" + (m.group(1) if m else url[-24:])
            if jid in seen:
                continue
            seen.add(jid); new += 1
            cells = [re.sub(r"\s+", " ", td.get_text(" ")).strip() for td in tr.find_all("td")]
            if not cells:  # tile layout: label/value pairs in divs and spans
                cells = [re.sub(r"\s+", " ", x.get_text(" ")).strip() for x in tr.find_all(["span", "div"]) if not x.find(["span", "div"])]
                cells = [c for c in cells if c and len(c) < 120]
            loc = tr.select_one(".jobLocation") or tr.find(id=re.compile("location-value", re.I)) or tr.find(class_=re.compile("location", re.I))
            loc = re.sub(r"\s+", " ", loc.get_text(" ")).strip() if loc else (cells[1] if len(cells) > 1 else "")
            grade = next((c for c in cells if re.match(r"^(ISA-|P-?\d|D-?\d|L-?\d|G-?\d|NO-?[A-E]?$)", c)), "")
            dates = [parse_date(c) for c in cells if parse_date(c)]
            title = re.sub(r"\s+", " ", a.get_text(" ")).strip()
            scope = "national" if re.search(r"ISA-N|^NO", grade) else ("intl" if re.search(r"ISA-P|^P|^D|^L", grade) else scope_from(title))
            out.append(item(id=jid, kind=src.get("kind", "V"), org=src["name"], title=title, country=loc[:80], scope=scope,
                            level=grade, deadline=dates[-1] if (dates and is_deadline) else "",
                            posted="" if is_deadline else (dates[-1] if dates else ""), url=url))
        if not rows or new == 0:
            break
    return out
