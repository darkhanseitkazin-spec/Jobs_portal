"""Split data/listings.json into 8 fixed chunk files for the portal database (each well under 256 KB)."""
import json, pathlib, sys
root = pathlib.Path(__file__).resolve().parent.parent
out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else root / "chunks"); out.mkdir(exist_ok=True)
d = json.loads((root / "data" / "listings.json").read_text(encoding="utf8"))
items = d["items"]
for it in items:
    it["req"] = (it.get("req") or "")[:700]
N = 8
size = max(1, -(-len(items) // N))
for i in range(N):
    part = items[i * size:(i + 1) * size]
    (out / ("c%d.json" % (i + 1))).write_text(json.dumps({"updated": d["updated"], "items": part}, ensure_ascii=False), encoding="utf8")
    print("c%d" % (i + 1), len(part))
