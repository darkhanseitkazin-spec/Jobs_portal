"""Run every source from sources.json, write data/listings.json and data/status.json."""
import json, importlib, datetime as dt, traceback, pathlib

ROOT = pathlib.Path(__file__).parent
DATA = ROOT / "data"

def main():
    DATA.mkdir(exist_ok=True)
    sources = json.loads((ROOT / "sources.json").read_text(encoding="utf8"))
    prev = {}
    try:
        for it in json.loads((DATA / "listings.json").read_text(encoding="utf8"))["items"]:
            prev.setdefault(it.get("source", ""), []).append(it)
    except Exception:
        pass
    today = dt.date.today().isoformat()
    items, status = [], []
    for src in sources:
        row = {"id": src["id"], "name": src["name"], "type": src["type"], "ok": False, "count": 0, "error": ""}
        try:
            mod = importlib.import_module("collectors." + src["type"])
            got = mod.collect(src)
            got = [g for g in got if g["title"] and g["url"] and (not g["deadline"] or g["deadline"] >= today)]
            for g in got:
                g["source"] = src["id"]
            row.update(ok=True, count=len(got))
            if not got:
                row["error"] = "0 items parsed"
            items += got
        except Exception as e:
            row["error"] = (type(e).__name__ + ": " + str(e))[:300]
            traceback.print_exc()
            keep = [p for p in prev.get(src["id"], []) if not p.get("deadline") or p["deadline"] >= today]
            items += keep  # source failed today: keep yesterday's still-open items
            row["count"] = len(keep)
        status.append(row)
        print(row)
    seen, uniq = set(), []
    for it in items:
        if it["id"] not in seen:
            seen.add(it["id"]); uniq.append(it)
    out = {"updated": dt.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"), "count": len(uniq), "items": uniq}
    (DATA / "listings.json").write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf8")
    (DATA / "status.json").write_text(json.dumps({"updated": out["updated"], "sources": status}, ensure_ascii=False, indent=1), encoding="utf8")
    print("total", len(uniq))

if __name__ == "__main__":
    main()
