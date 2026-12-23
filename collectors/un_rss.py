"""careers.un.org RSS feed: consultants (CON) and professional staff (P, D, NO, FS)."""
import re, xml.etree.ElementTree as ET
from .common import get, item

def collect(src):
    root = ET.fromstring(get(src["url"]).content)
    out = []
    for it in root.iter("item"):
        desc = re.sub(r"<br\s*/?>", "\n", it.findtext("description") or "", flags=re.I)
        f = {}
        for line in desc.split("\n"):
            if ":" in line:
                k, v = line.split(":", 1)
                f[k.strip()] = v.strip()
        lv = f.get("Level", "")
        if lv == "CON":
            kind = "A"
        elif re.match(r"^(P-|D-|NO-|FS-)", lv):
            kind = "V"
        else:
            continue
        title = (it.findtext("title") or "").strip()
        m = re.search(r"(\d{2})/(\d{2})/(\d{4})", f.get("Deadline", ""))
        deadline = "%s-%s-%s" % (m.group(3), m.group(1), m.group(2)) if m else ""
        tl = title.lower()
        if kind == "V":
            scope = "national" if lv.startswith("NO") else "intl"
        else:
            scope = "intl" if "international" in tl else ("national" if re.search(r"\bnational\b|\blocal\b", tl) else "unknown")
        jid = f.get("Job ID", "")
        out.append(item(id="UN" + jid, kind=kind, org=f.get("Department/Office", "United Nations"), title=title,
                        country=f.get("Duty Station", "").title(), scope=scope, level=lv, deadline=deadline,
                        req=" / ".join(x for x in (f.get("Job Network", ""), f.get("Job Family", "")) if x),
                        url=(it.findtext("link") or "").strip()))
    return out
