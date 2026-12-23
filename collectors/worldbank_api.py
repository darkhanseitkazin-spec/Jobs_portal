"""World Bank procurement notices API: open REOIs for individual consultants."""
import datetime as dt, re
from .common import get, text_of, find_deadline, scope_from, item

API = "https://search.worldbank.org/api/v2/procnotices"

def collect(src):
    out, today = [], dt.date.today()
    cutoff = today - dt.timedelta(days=45)
    for os_ in range(0, 1500, 500):
        r = get(API, params={"format": "json", "rows": 500, "os": os_, "srt": "noticedate", "order": "desc",
                             "notice_type_exact": "Request for Expression of Interest"})
        rows = r.json().get("procnotices") or []
        if not rows:
            break
        stop = False
        for n in rows:
            try:
                posted = dt.datetime.strptime(n.get("noticedate", ""), "%d-%b-%Y").date()
            except ValueError:
                continue
            if posted < cutoff:
                stop = True
                continue
            if "INDV" not in (n.get("procurement_method_code") or "") and \
               "individual" not in (n.get("procurement_method_name") or "").lower():
                continue
            t = text_of(n.get("notice_text"))
            deadline = find_deadline(t, today)
            if not deadline and (today - posted).days > 21:
                continue  # no readable deadline and already old: most likely closed
            qi = re.search(r"qualif|required experience|requirements|selection criteria|shortlisting criteria", t, re.I)
            req = t[qi.start():qi.start() + 1500] if qi else t[:1500]
            cm = re.search(r"Country\s*[:\-–]\s*((?:[A-Z][A-Za-z.'\-]+)(?:\s+(?!Project|Name|Credit|Loan|Grant|Assignment|Consulting|Individual|Request|Financing|Title)(?:of|and|the|[A-Z][A-Za-z.'\-]+)){0,5})", t[:1500])
            out.append(item(id=n["id"], kind="A", org="World Bank", title=n.get("bid_description") or "",
                            country=cm.group(1) if cm else "", scope=scope_from((n.get("bid_description") or "") + " " + t[:400]),
                            deadline=deadline, posted=posted.isoformat(), project=n.get("project_name") or "", req=req,
                            url="https://projects.worldbank.org/en/projects-operations/procurement-detail/" + n["id"]))
        if stop:
            break
    return out
