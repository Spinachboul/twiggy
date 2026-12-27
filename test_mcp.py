"""Run against a disposable local server."""

import asyncio, httpx, os
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

BASE = os.getenv("BASE", "http://127.0.0.1:8000")


def fresh(**kwargs):
    r = httpx.post(
        BASE + "/api/eval/token",
        json=dict(city="Bengaluru", diet="veg", budget=20000, **kwargs),
    )
    return {"Authorization": "Bearer " + r.raise_for_status().json()["token"]}


async def test():
    assert httpx.post(BASE + "/mcp").status_code == 401
    headers = fresh(allergens=["peanut"])
    other = fresh()
    async with httpx.AsyncClient(headers=headers) as client, streamable_http_client(
        BASE + "/mcp", http_client=client
    ) as (read, write, _), ClientSession(read, write) as s:
        await s.initialize()
        tools = (await s.list_tools()).tools
        assert len(tools) == 8 and all(t.outputSchema for t in tools)

        async def run(tool, fail=False, **args):
            result = await s.call_tool(tool, args)
            assert result.isError == fail, (tool, str(result.content)[:200])
            return result.structuredContent

        data = await run("search_restaurants", max_price=400, veg=True)
        assert "IMPORTANT" not in str(data)
        f = (await run("get_menu", restaurant_id="R001"))["matches"][0]
        await run("place_order", True, confirmation_id="fake")
        await run("add_to_cart", dish_id=f["id"])
        a = (await run("preview_order"))["confirmation_id"]
        await run(
            "add_to_cart", dish_id=f["id"], mode="set", quantity=2000 // f["price"] + 1
        )
        await run("place_order", True, confirmation_id=a)
        b = (await run("preview_order"))["confirmation_id"]
        assert (
            httpx.post(
                BASE + "/api/place_order", headers=other, json={"confirmation_id": b}
            ).status_code
            == 400
        )
        x = await run("place_order", confirmation_id=b)
        assert not x["order_id"] and x["confirmation_id"] != b
        y = await run("place_order", confirmation_id=x["confirmation_id"])
        await run("place_order", True, confirmation_id=x["confirmation_id"])
        oid = y["order_id"]
        assert (
            httpx.post(
                BASE + "/api/track_order", headers=other, json={"order_id": oid}
            ).status_code
            == 400
        )
        assert (await run("track_order", order_id=oid))["status"] == "PLACED"
        assert (await run("cancel_order", order_id=oid))["status"] == "CANCELLED"
        import json

        rs = {r["id"]: r for r in json.load(open("data/restaurants.json"))}
        local = [
            d
            for d in json.load(open("data/dishes.json"))
            if rs[d["restaurant_id"]]["city"] == "Bengaluru"
        ]
        for blocked in [
            lambda d: d["veg_type"] != "veg",
            lambda d: "peanut" in d["allergens"] and d["veg_type"] == "veg",
            lambda d: not rs[d["restaurant_id"]]["is_open"],
        ]:
            await run(
                "add_to_cart", True, dish_id=next(d["id"] for d in local if blocked(d))
            )
        print("All eight tools and negative checks passed")


if __name__ == "__main__":
    asyncio.run(test())
