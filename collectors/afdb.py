"""African Development Bank consultancies page: keep notices for individual consultants."""
import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from .common import get, parse_date, scope_from, item

def collect(src):
    out, seen = [], set()
    for page in range(0, 6):
        html = get(src["url"] + ("?page=%d" % page if page else "")).text
        soup = BeautifulSoup(html, "html.parser")
        new = 0
        for a in soup.find_all("a", href=re.compile(r"/consultants/")):
            url = urljoin(src["url"], a["href"])
            if url in seen or url.rstrip("/").endswith("/consultants"):
                continue
            row = a.find_parent("tr") or a.find_parent("div", class_=re.compile("views-row")) or a.parent
            txt = re.sub(r"\s+", " ", row.get_text(" ")).strip()
            if re.search(r"\bfirm\b", txt, re.I) and not re.search(r"individual", txt, re.I):
                continue
            seen.add(url); new += 1
            dates = [parse_date(m) for m in re.findall(r"\d{1,2}[-\s][A-Za-z]{3,9}[-\s]\d{2,4}", txt)]
            dates = [d for d in dates if d]
            title = re.sub(r"\s+", " ", a.get_text(" ")).strip()
            m = re.search(r"-(\d{4,})/?$", url)
            out.append(item(id="AFDB" + (m.group(1) if m else str(abs(hash(url)))[:10]), kind="A", org="African Development Bank",
                            title=re.sub(r"^EOI\s*[-–:]\s*", "", title), scope=scope_from(title),
                            deadline=max(dates) if dates else "", posted=min(dates) if len(dates) > 1 else "", url=url))
        if new == 0:
            break
    return out
