"""Open pages in a real browser and record what they show: rendered job links and the JSON calls they make.
Diagnostic only; output goes to data/debug/b_<id>.txt. robots.txt is respected."""
import json, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from collectors.common import allowed, UA
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "debug"; OUT.mkdir(parents=True, exist_ok=True)
BUA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36 " + UA

def probe(pw, src):
    lines = ["url: " + src["url"]]
    ok = allowed(src["url"])
    lines.append("robots_allowed: %s" % ok)
    if not ok:
        return lines
    br = pw.chromium.launch()
    ctx = br.new_context(user_agent=BUA, locale="en-US", viewport={"width": 1280, "height": 1600})
    page = ctx.new_page()
    calls = []
    def on_resp(r):
        try:
            ct = r.headers.get("content-type", "")
            if "json" in ct and r.request.resource_type in ("xhr", "fetch"):
                body = r.text()
                if len(body) > 1500:
                    calls.append("%s %s [%d] post=%s :: %s" % (r.request.method, r.url[:400], len(body), (r.request.post_data or "")[:300], re.sub(r"\s+", " ", body[:500])))
        except Exception:
            pass
    page.on("response", on_resp)
    try:
        resp = page.goto(src["url"], wait_until="domcontentloaded", timeout=60000)
        lines.append("status: %s" % (resp.status if resp else "?"))
        try:
            page.wait_for_load_state("networkidle", timeout=25000)
        except Exception:
            lines.append("networkidle: timeout")
        page.wait_for_timeout(4000)
        lines += ["final_url: " + page.url, "title: " + page.title()[:150]]
        links = page.eval_on_selector_all("a[href]", "els => els.map(a => [a.href, (a.innerText||'').trim().replace(/\\s+/g,' ').slice(0,110)])")
        lines.append("anchors: %d" % len(links))
        seen, jl = set(), []
        for h, t in links:
            if re.search(r"job|vacan|requisition|opening|posting|notice|csrn|opportunit|position|detail", h, re.I) and h not in seen and len(t) > 8:
                seen.add(h); jl.append(t + " -> " + h[:230])
        lines.append("job-like links: %d" % len(jl))
        lines += jl[:30]
        lines.append("--- json calls (%d) ---" % len(calls))
        lines += calls[:10]
        lines.append("--- body text ---")
        lines.append(re.sub(r"\s+", " ", page.inner_text("body"))[:1800])
    except Exception as e:
        lines.append("error: " + repr(e)[:300])
    br.close()
    return lines

def main():
    srcs = json.loads((ROOT / "probes.json").read_text(encoding="utf8"))
    only = set(sys.argv[1:])
    with sync_playwright() as pw:
        for s in srcs:
            if only and s["id"] not in only:
                continue
            try:
                lines = probe(pw, s)
            except Exception as e:
                lines = ["url: " + s["url"], "fatal: " + repr(e)[:300]]
            (OUT / ("b_" + s["id"] + ".txt")).write_text("\n".join(lines), encoding="utf8")
            print(s["id"], "|", " | ".join(l for l in lines if l.startswith(("robots", "status", "job-like", "--- json", "error", "fatal"))))

main()
