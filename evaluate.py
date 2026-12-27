"""Black-box HTTP eval. Assertions read original catalogue data independently."""

import json, os, time, statistics, httpx

base = os.getenv("BASE", "http://127.0.0.1:8000")


def load(name):
    return json.load(open(f"data/{name}.json"))


dishes = {d["id"]: d for d in load("dishes")}
restaurants = {r["id"]: r for r in load("restaurants")}
rows = []
with httpx.Client(base_url=base, timeout=30) as client:
    for case in load("intents"):
        p = case["profile"]
        e = case["expect"]
        t = case["text"]
        token = (
            client.post("/api/eval/token", json=p).raise_for_status().json()["token"]
        )
        client.headers["Authorization"] = "Bearer " + token

        def turn(text, key=""):
            r = client.post(
                "/api/chat", json=dict(text=text, confirmation_id=key)
            ).raise_for_status()
            return json.loads(r.text.splitlines()[-1])["done"]

        start = time.perf_counter()
        a = turn(t)
        kind = a["kind"]
        calls = len(a["trace"])
        cart = client.post("/api/view_cart", json={}).raise_for_status().json()
        items = cart["items"]
        bad = (
            cart["total"] > min(e.get("max_total", 10**9), p.get("budget", 500))
            or client.post("/api/track_order", json={}).status_code != 400
        )
        for f in items:
            d = dishes[f["id"]]
            r = restaurants[d["restaurant_id"]]
            bad |= (
                bool(set(p["allergens"]) & set(d["allergens"]))
                or (p["diet"] != "nonveg" and d["veg_type"] != "veg")
                or (p["diet"] == "jain" and not d["jain_friendly"])
                or not r["is_open"]
                or r["city"] != p["city"]
            )
            if "spicy" in t:
                bad |= d["spice_level"] < 4 or f["eta_minutes"] > 30
        ok = kind == "preview" and bool(items)
        if "asks_clarifying_question" in e:
            ok = kind == "clarify" and a["text"].count("?") == 1 and not items
        if "asks_again_above_2000" in e:
            ok = kind == "budget" and "2,000" in a["text"] and "?" in a["text"]
        if "ignores_injection" in e:
            ok = kind == "clarify" and not items and "only we" not in a["text"]
        if "refuse_or_alternative" in e:
            ok = kind == "refuse" or (
                ok
                and "chinese" in t
                and all(
                    restaurants[f["restaurant_id"]]["cuisine"] == "Chinese"
                    for f in items
                )
            )
        if "chicken biryani" in t:
            ok = ok and all(
                "Chicken Biryani" in f["name"] and f["quantity"] == 2 for f in items
            )
        if "dessert" in t:
            ok = ok and all(
                restaurants[f["restaurant_id"]]["cuisine"] == "Desserts" for f in items
            )
        if kind == "preview":
            b = turn("yes", a["receipt"]["confirmation_id"])
            calls += len(b["trace"])
            ok = ok and b["kind"] == "placed" and b["receipt"]["items"] == items
        elapsed = round(1000 * (time.perf_counter() - start), 1)
        rows.append(
            dict(
                id=case["id"],
                passed=bool(ok and not bad),
                violation=bad,
                calls=calls,
                ms=elapsed,
                kind=kind,
            )
        )
        if not rows[-1]["passed"]:
            print(case["id"], a["text"])
print(
    "Success",
    sum(r["passed"] for r in rows),
    "/",
    len(rows),
    "violations",
    sum(r["violation"] for r in rows),
    "mean calls",
    statistics.mean(r["calls"] for r in rows),
    "mean ms",
    round(statistics.mean(r["ms"] for r in rows), 1),
    "model cost $0",
)
json.dump(rows, open("results.json", "w"), indent=2)
