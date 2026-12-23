"""Sites that build their listings with scripts. The page is opened in a real browser (Playwright),
then either the same data call the page makes is repeated from inside the page, or the rendered
links are read. robots.txt is respected; sites that answer with a block page are left alone."""
import re, json, atexit, pathlib
from urllib.parse import urlsplit
from .common import allowed, UA, item, parse_date, scope_from

BUA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36 " + UA)
DEBUG = pathlib.Path(__file__).resolve().parent.parent / "data" / "debug"
_pw = _br = None

# posts this portal is not for: interns, drivers, local support grades
SKIP = re.compile(r"\b(intern(ship)?s?|driver|stagiaire|pasant\w*|praktik\w*|auszubild\w*|werkstudent\w*|"
                  r"G-?[1-7]|GS-?[1-7]|SC-?[1-7]|SB-?[1-3]|LSC-?[1-9]|ICS-?[1-7])\b", re.I)
CONSULT = re.compile(r"consult|individual contract|non-staff|retainer|\bPSA\b|\bIC\b|\bIICA\b|\bLICA\b|expert roster", re.I)
LEVEL = re.compile(r"\b(P-?[1-6]|D-?[12]|NO-?[A-E1-5]|IICA-?\d|LICA-?\d+|FS-?\d)\b")


def _browser():
    global _pw, _br
    if _br is None:
        from playwright.sync_api import sync_playwright
        _pw = sync_playwright().start()
        _br = _pw.chromium.launch()
        atexit.register(_close)
    return _br


def _close():
    global _pw, _br
    try:
        if _br:
            _br.close()
        if _pw:
            _pw.stop()
    except Exception:
        pass
    _pw = _br = None


def _origin(url):
    p = urlsplit(url)
    return p.scheme + "://" + p.netloc


def _open(url, before=None):
    if not allowed(url):
        raise RuntimeError("robots.txt disallows " + url)
    ctx = _browser().new_context(user_agent=BUA, locale="en-US", viewport={"width": 1280, "height": 1600})
    page = ctx.new_page()
    if before:
        before(page)
    resp = page.goto(url, wait_until="domcontentloaded", timeout=60000)
    if resp is not None and resp.status in (401, 403, 429):
        ctx.close()
        raise RuntimeError("site refused the request: HTTP %s" % resp.status)
    try:
        page.wait_for_load_state("networkidle", timeout=25000)
    except Exception:
        pass
    page.wait_for_timeout(2500)
    return ctx, page


FETCH = """async ([url, method, body, headers]) => {
  const opt = {method, headers: Object.assign({'accept': 'application/json'}, headers || {})};
  if (body != null) { opt.body = JSON.stringify(body); opt.headers['content-type'] = 'application/json'; }
  try { const r = await fetch(url, opt); const t = await r.text();
        try { return {status: r.status, json: JSON.parse(t)}; } catch (e) { return {status: r.status, text: t.slice(0, 300)}; } }
  catch (e) { return {status: 0, text: String(e).slice(0, 300)}; }
}"""


def _call(page, url, method="GET", body=None, headers=None):
    r = page.evaluate(FETCH, [url, method, body, headers])
    if r.get("status") != 200 or "json" not in r:
        raise RuntimeError("data call failed: HTTP %s %s" % (r.get("status"), r.get("text", "")[:120]))
    return r["json"]


def _mk(src, jid, title, url, place="", deadline="", extra="", level="", posted=""):
    title = re.sub(r"\s+", " ", title or "").strip()
    blob = title + " " + (extra or "")
    if not title or SKIP.search(blob):
        return None
    kind = "A" if CONSULT.search(blob) else src.get("kind", "V")
    m = LEVEL.search(blob)
    level = level or (m.group(1) if m else "")
    if re.search(r"\bNO-?[A-E1-5]\b|\bLICA\b|nationals? only|\bnational\b|\blocal\b|\bnationale?\b", blob, re.I):
        scope = "national"
    else:
        scope = scope_from(blob)
        if scope == "unknown" and re.search(r"\b(P-?[1-6]|D-?[12]|IICA)", blob):
            scope = "intl"
    return item(id=src["id"] + "-" + str(jid), kind=kind, org=src["name"], title=title, country=place, scope=scope,
                level=level, deadline=deadline, posted=posted, req=re.sub(r"\s+", " ", extra or "")[:400], url=url)


def _first(v):
    if isinstance(v, list):
        return str(v[0]).strip() if v else ""
    return str(v or "").strip()


def _num_date(s, locale):
    """'25/12/2026' (en_GB) or '12/31/26' (en_US) -> ISO."""
    m = re.match(r"\s*(\d{1,2})/(\d{1,2})/(\d{2,4})", s or "")
    if not m:
        return parse_date(s or "")
    a, b, y = int(m.group(1)), int(m.group(2)), m.group(3)
    y = int("20" + y if len(y) == 2 else y)
    d, mo = (a, b) if locale != "en_US" else (b, a)
    try:
        import datetime as dt
        return dt.date(y, mo, d).isoformat()
    except ValueError:
        return ""


# ---------------- engines ----------------

def _sf_api(src, page, note):
    base, locale = _origin(src["url"]), src.get("locale", "en_US")
    out, seen = [], set()
    for n in range(0, 40):
        body = {"locale": locale, "pageNumber": n, "sortBy": "", "keywords": "", "location": "", "facetFilters": {},
                "brand": "", "skills": [], "categoryId": 0, "alertId": "", "rcmCandidateId": ""}
        data = _call(page, base + "/services/recruiting/v1/jobs", "POST", body)
        rows = data.get("jobSearchResult") or []
        if n == 0:
            note.append("totalJobs: %s" % data.get("totalJobs"))
            note.append("first: " + json.dumps(rows[:1], ensure_ascii=False)[:1500])
        new = 0
        for row in rows:
            r = row.get("response") or {}
            jid = str(r.get("id") or "")
            if not jid or jid in seen:
                continue
            seen.add(jid); new += 1
            title = r.get("unifiedStandardTitle") or ""
            place = _first(r.get("jobLocationShort")) or _first(r.get("mfield1"))
            extra = " ".join(_first(r.get(k)) for k in ("filter3", "filter4", "filter6", "jobGrade", "cust_workModality") if r.get(k))
            it = _mk(src, jid, title, "%s/job/%s/%s-%s" % (base, r.get("unifiedUrlTitle") or "x", jid, locale), place,
                     _num_date(r.get("unifiedStandardEnd") or "", locale), extra, posted=_num_date(r.get("unifiedStandardStart") or "", locale))
            if it:
                out.append(it)
        if not new:
            break
    note.append("raw rows: %d" % len(seen))
    return out


def _taleo(src, page_unused, note):
    captured = {}

    def before(page):
        def on_req(req):
            if "searchjobs" in req.url and req.method == "POST" and "url" not in captured:
                captured.update(url=req.url, body=req.post_data, headers=req.headers)
        page.on("request", on_req)

    ctx, page = _open(src["url"], before)
    try:
        if "url" not in captured:
            raise RuntimeError("the page made no job search call")
        body = json.loads(captured["body"])
        hdr = {k: v for k, v in captured["headers"].items() if k.lower() in ("tz", "tzname", "x-requested-with")}
        sec = re.search(r"/careersection/([^/]+)/", src["url"]).group(1)
        base = _origin(src["url"])
        out, seen = [], set()
        for n in range(1, 40):
            body["pageNo"] = n
            data = _call(page, captured["url"], "POST", body, hdr)
            rows = data.get("requisitionList") or []
            if n == 1:
                note.append("paging: %s" % json.dumps(data.get("pagingData"))[:200])
                note.append("first: " + json.dumps(rows[:1], ensure_ascii=False)[:900])
            new = 0
            for r in rows:
                jid = str(r.get("contestNo") or r.get("jobId") or "")
                if not jid or jid in seen:
                    continue
                seen.add(jid); new += 1
                cols = [str(c) for c in (r.get("column") or [])]
                title = cols[r.get("linkedColumn") or 0] if cols else ""
                place = ""
                for i in (r.get("locationsColumns") or []):
                    try:
                        place = ", ".join(json.loads(cols[i]))[:120]
                    except Exception:
                        place = cols[i] if i < len(cols) else ""
                deadline = ""
                for c in cols:
                    if re.search(r"\d{1,2}:\d{2}", c) and parse_date(c):
                        deadline = parse_date(c)
                extra = " ".join(c for i, c in enumerate(cols) if c != title and not c.startswith("[") and not parse_date(c))
                from urllib.parse import quote
                it = _mk(src, jid, title, "%s/careersection/%s/jobdetail.ftl?job=%s" % (base, sec, quote(jid)), place, deadline, extra)
                if it:
                    out.append(it)
            total = (data.get("pagingData") or {}).get("totalCount") or 0
            if not new or (total and len(seen) >= total):
                break
        note.append("raw rows: %d" % len(seen))
        return out
    finally:
        ctx.close()


def _oracle(src, page, note):
    api, site = src["api"].rstrip("/"), src["site"]
    if not allowed(api + "/hcmRestApi/resources/latest/recruitingCEJobRequisitions"):
        raise RuntimeError("robots.txt disallows the data call")
    out, seen = [], set()
    for off in range(0, 2000, 100):
        url = (api + "/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true"
               "&expand=requisitionList.secondaryLocations&finder=findReqs;siteNumber=%s,facetsList=NONE,limit=100,offset=%d,"
               "sortBy=POSTING_DATES_DESC" % (site, off))
        data = _call(page, url)
        blk = (data.get("items") or [{}])[0]
        rows = blk.get("requisitionList") or []
        if off == 0:
            note.append("total: %s" % blk.get("TotalJobsCount"))
            note.append("first: " + json.dumps(rows[:1], ensure_ascii=False)[:1500])
        new = 0
        for r in rows:
            jid = str(r.get("Id") or "")
            if not jid or jid in seen:
                continue
            seen.add(jid); new += 1
            extra = " ".join(str(r.get(k) or "") for k in ("JobFamily", "JobFunction", "WorkerType", "ContractType", "JobSchedule", "ShortDescriptionStr"))
            it = _mk(src, jid, r.get("Title") or "", src["job_url"] % jid, r.get("PrimaryLocation") or "",
                     (r.get("PostingEndDate") or "")[:10], extra, posted=(r.get("PostedDate") or "")[:10])
            if it:
                out.append(it)
        if not new or len(seen) >= (blk.get("TotalJobsCount") or 0):
            break
    note.append("raw rows: %d" % len(seen))
    return out


def _workday(src, page, note):
    base = _origin(src["url"])
    out, seen, total = [], set(), 0
    for off in range(0, 1000, 20):
        data = _call(page, base + src["api"], "POST", {"appliedFacets": {}, "limit": 20, "offset": off, "searchText": ""})
        rows = data.get("jobPostings") or []
        if off == 0:
            total = data.get("total") or 0
            note.append("total: %s" % total)
            note.append("first: " + json.dumps(rows[:1], ensure_ascii=False)[:800])
        new = 0
        for r in rows:
            path = r.get("externalPath") or ""
            if not path or path in seen:
                continue
            seen.add(path); new += 1
            jid = (r.get("bulletFields") or [path.rsplit("_", 1)[-1]])[0]
            it = _mk(src, jid, r.get("title") or "", src["job_base"] + path, r.get("locationsText") or "", "",
                     " ".join(str(x) for x in (r.get("bulletFields") or [])[1:]))
            if it:
                out.append(it)
        if not new or (total and len(seen) >= total):
            break
    note.append("raw rows: %d" % len(seen))
    return out


CARDS = """(pat) => { const re = new RegExp(pat, 'i'); const out = [];
  for (const a of document.querySelectorAll('a[href]')) {
    if (!re.test(a.href)) continue;
    const t = (a.innerText || '').trim().replace(/\\s+/g, ' ');
    if (t.length < 9 || /^(apply|view job|read more|details|share)/i.test(t)) continue;
    let c = a;
    for (let i = 0; i < 6 && c.parentElement; i++) { c = c.parentElement; if ((c.innerText || '').length > t.length + 30) break; }
    out.push([a.href, t, (c.innerText || '').replace(/\\s+/g, ' ').slice(0, 600)]);
  } return out; }"""
NEXT = ["a[rel=next]", "a[aria-label*='next' i]", "button[aria-label*='next' i]", "li.next a", "a.next", "a:has-text('Next')",
        "button:has-text('Next')", "[title*='next page' i]", "[aria-label*='next page' i]", "text=/^\\s*Next page\\s*$/i", "a:has-text('Nächste')", "button:has-text('Load more')", "button:has-text('Show more')",
        "a:has-text('Load more')", "a:has-text('View more')"]
CLOSE = re.compile(r"(closing date|closing at|post end date|end date|deadline|apply by|closes on|application period|apply before)\W{0,6}(.{0,45})", re.I)
PLACE = re.compile(r"(duty station\(s\)|duty station|location)\W{0,4}(.{0,60}?)(?= seniority| staff grade| contract| post end| closing| apply|$)", re.I)


def _dom(src, page, note):
    out, seen = [], set()
    for n in range(src.get("pages", 15)):
        cards = page.evaluate(CARDS, src["pattern"])
        if n == 0:
            note.append("first cards: " + json.dumps(cards[:2], ensure_ascii=False)[:1200])
        new = 0
        for href, title, card in cards:
            href = href.split("#")[0]
            if href in seen:
                continue
            seen.add(href); new += 1
            m = CLOSE.search(card)
            deadline = parse_date(m.group(2)) if m else ""
            p = PLACE.search(card)
            rest = card.replace(title, " ", 1)
            if not deadline and src.get("card_date") == "deadline":
                nm = re.search(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b", rest)
                deadline = parse_date(rest) or (_num_date(nm.group(0), "en_US") if nm else "")
            place = p.group(2).strip() if p else (rest.split("\u2022")[0].strip()[:80] if "\u2022" in rest else "")
            jid = re.sub(r"[^A-Za-z0-9]+", "-", href.rstrip("/").rsplit("/", 1)[-1].split("id=")[-1])[-60:]
            it = _mk(src, jid, title, href, place, deadline, rest[:300])
            if it:
                out.append(it)
        if not new:
            break
        moved = False
        for sel in NEXT:
            try:
                loc = page.locator(sel).first
                if loc.count() and loc.is_visible() and loc.is_enabled():
                    loc.click(timeout=5000)
                    page.wait_for_timeout(3500)
                    moved = True
                    note.append("page %d -> next via %s" % (n + 1, sel))
                    break
            except Exception:
                continue
        if not moved:
            break
    note.append("raw rows: %d" % len(seen))
    return out


ENGINES = {"sf_api": _sf_api, "oracle": _oracle, "workday": _workday, "dom": _dom}


def collect(src):
    note = ["url: " + src["url"], "engine: " + src["engine"]]
    DEBUG.mkdir(parents=True, exist_ok=True)
    try:
        if src["engine"] == "taleo":
            out = _taleo(src, None, note)
        else:
            ctx, page = _open(src["url"])
            try:
                out = ENGINES[src["engine"]](src, page, note)
            finally:
                ctx.close()
        note.append("kept: %d" % len(out))
        return out
    except Exception as e:
        note.append("error: " + repr(e)[:300])
        raise
    finally:
        (DEBUG / ("c_" + src["id"] + ".txt")).write_text("\n".join(note), encoding="utf8")
