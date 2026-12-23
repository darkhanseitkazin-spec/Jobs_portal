"""UNDP procurement notices: keep individual contractor (IC) notices only."""
import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from .common import get, parse_date, scope_from, item

def collect(src):
    html = get(src["url"]).text
    soup = BeautifulSoup(html, "html.parser")
    out, seen = [], set()
    for a in soup.find_all("a", href=re.compile(r"view_(negotiation|notice)\.cfm", re.I)):
        url = urljoin(src["url"], a["href"])
        m = re.search(r"(?:nego_id|notice_id)=(\d+)", url)
        if not m or m.group(1) in seen:
            continue
        block = a
        txt = re.sub(r"\s+", " ", block.get_text(" ")).strip()
        for _ in range(4):  # climb until the block holds the whole row
            if "Deadline" in txt or len(txt) > 200:
                break
            block = block.parent
            txt = re.sub(r"\s+", " ", block.get_text(" ")).strip()
        if not re.search(r"\bIC\b|Individual contractor", txt, re.I):
            continue
        seen.add(m.group(1))
        def field(label, stop):
            mm = re.search(label + r"\s*:?\s*(.+?)\s*(?=" + stop + r"|$)", txt)
            return mm.group(1).strip() if mm else ""
        title = field(r"Title", r"Ref No|UNDP Office|Procurement Process|Process|Deadline|Posted") or txt[:160]
        office = field(r"UNDP Office/Country", r"Procurement Process|Process|Deadline|Posted")
        country = office.split("/")[-1].title() if office else ""
        dm = re.search(r"Deadline\s*:?\s*(.{0,40})", txt)
        pm = re.search(r"Posted\s*:?\s*(.{0,24})", txt)
        out.append(item(id="UNDP" + m.group(1), kind="A", org="UNDP", title=title, country=country,
                        scope=scope_from(title), deadline=parse_date(dm.group(1)) if dm else "",
                        posted=parse_date(pm.group(1)) if pm else "", url=url))
    return out
