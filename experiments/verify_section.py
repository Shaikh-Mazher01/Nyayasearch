import json, collections
rows = [json.loads(l) for l in open("data/processed/sections.jsonl", encoding="utf-8") if l.strip()]
print(len(rows), dict(collections.Counter(r["short"] for r in rows)))
print("omitted:", sum(r["status"] == "omitted" for r in rows))
print("empty titles:", sum(1 for r in rows if not r["title"]))
