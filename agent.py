"""A constrained dialogue planner. No model can authorize a purchase."""

import re
import commerce as c
from planner import discover

names = {d["name"].lower().split(" (")[0] for d in c.dishes.values()}
words = set(" ".join(names).split()) - {"veg", "egg"}
numbers = {"one": 1, "two": 2, "three": 3, "four": 4, "do": 2, "ek": 1}


# define the quantity for the agent
def quantity(t):
    m = re.search(
        r"\b(\d+|one|two|three|four|ek|do)\b(?!\s*(?:min|rs|rupees|ke andar))",
        re.sub(r"(under|below|within|budget|upto|up to|₹)\s*₹?\s*\d+", "", t),
    )
    if not m:
        return 1
    s = m[1]
    return int(s) if s.isdigit() else numbers[s]


# instruct the agent how to parse the query
def parse(t):
    t = (
        t.replace("biryanis", "biryani")
        .replace("teekha", "spicy")
        .replace("teekhi", "spicy")
        .replace("meetha", "dessert")
    )
    filters = {}
    price = re.search(
        # some possible budget or time search keywords
        r"(?:under|below|budget|within|up to|upto)\s*₹?\s*(\d+)(?!\d|\s*min)|₹?\s*(\d+)\s*ke andar",
        t,
    )
    if price:
        filters["max_price"] = int(price[1] or price[2])
    eta = re.search(r"(\d+)\s*min", t)
    if eta:
        filters["max_eta"] = int(eta[1])
    if re.search("less spicy|mild|not spicy|kam spicy|light", t):
        filters["max_spice"] = 2
    elif "spicy" in t:
        filters["min_spice"] = 4
    if "jain" in t:
        filters.update(jain=True, veg=True)
    elif re.search(r"(?<!non )(?<!non-)\bveg(?:etarian)?\b", t):
        filters["veg"] = True
    excluded = []
    for a in c.allergens:
        term = a.replace("_", " ")
        if re.search(
            r"(no |without |avoid |allergic to )" + term + "s?\\b|" + term + "[- ]free",
            t,
        ):
            excluded.append(a)
    if "no nuts" in t:
        excluded += ["tree_nut", "peanut"]
    if excluded:
        filters["exclude"] = excluded
    for cuisine in sorted({r["cuisine"] for r in c.restaurants.values()} - {"Biryani"}):
        if cuisine.lower().rstrip("s") in t:
            filters["cuisine"] = cuisine
    for r in c.restaurants.values():
        if re.search(r"\b" + re.escape(r["name"].lower()) + r"\b", t):
            filters["restaurant_id"] = r["id"]
            t = t.replace(r["name"].lower(), "")
            break
    if "from " in t and "restaurant_id" not in filters:
        raise ValueError(
            "Which listed restaurant should I use? I could not identify that name."
        )
    if "egg" in excluded:
        t = re.sub(r"(?:without |no |avoid |allergic to )eggs?|egg[- ]free", "", t)
    food = [w for w in re.findall("[a-z]+", t) if w in words or w == "egg"]
    if food:
        filters["query"] = " ".join(food)
    return filters, quantity(t)


# 
def dialogue(text, ticket, trace, invoke):
    t = text.lower().strip().rstrip("!.?")

    def call(fn, **kwargs):
        trace.append(
            dict(
                tool=fn.__name__,
                args={k: v for k, v in kwargs.items() if k != "confirmation_id"},
            )
        )
        return invoke(fn, kwargs) if invoke else fn(**kwargs)

    def reply(kind, message, r=None):
        return dict(
            kind=kind, text=message, trace=trace, receipt=r.model_dump() if r else None
        )

    def show(r):
        lines = ", ".join(f"{f.quantity} × {f.name} at {f.restaurant}" for f in r.items)
        warning = (
            " Above ₹2,000. Please confirm again."
            if r.message.startswith("Confirm again")
            else (
                " Two approvals needed above ₹2,000."
                if r.requires_second_confirmation
                else ""
            )
        )
        return reply(
            "preview",
            f"{lines} · ₹{r.total} · {r.eta_minutes} min to {r.address}.{warning} Place this order? Reply yes or no.",
            r,
        )

    if t in ("yes", "confirm", "haan", "ha", "yes please"):
        if not ticket:
            return reply("clarify", "Which cart should I preview? Type preview first.")
        r = call(c.place_order, confirmation_id=ticket)
        return (
            show(r)
            if not r.order_id
            else reply("placed", f"Order {r.order_id} placed for ₹{r.total}.", r)
        )
    if t in ("no", "nahi", "stop"):
        with c.transaction() as db:
            db.execute(
                "UPDATE users SET ticket=NULL WHERE id=? AND ticket=?",
                (c.user.get(), ticket),
            )
        return reply("declined", "Skipped checkout. Your basket is unchanged.")
    if t in ("clear", "clear cart", "empty cart"):
        return reply(
            "cart", "Cart cleared.", call(c.add_to_cart, dish_id="", mode="clear")
        )
    if t in ("preview", "checkout", "order now", "place order"):
        return show(call(c.preview_order))
    if "track" in t or "status" in t or t in ("cancel order", "cancel my order"):
        r = call(c.track_order)
        if t.startswith("cancel"):
            r = call(c.cancel_order, order_id=r.order_id)
        return reply("status", r.status, r)
    cart = call(c.view_cart)
    if t in ("cart", "view cart", "show cart"):
        return reply("cart", f"{len(cart.items)} lines · ₹{cart.total}", cart)
    if "usual" in t or "reorder" in t:
        last = call(c.track_order)
        if cart.items or last.status == "CANCELLED" or len(last.items) != 1:
            return reply(
                "clarify", "Which dish would you like to repeat in an empty basket?"
            )
        f = last.items[0]
        call(c.add_to_cart, dish_id=f.id, quantity=f.quantity)
    elif re.fullmatch(r"(?:add )?d[0-9]{4}", t):
        call(c.add_to_cart, dish_id=t[-5:].upper())
    elif t.startswith(("make it", "change quantity", "double it")):
        if len(cart.items) != 1:
            return reply("clarify", "Which dish should I change?")
        f = cart.items[0]
        if t != "double it" and not re.search(r"\b(one|two|three|four|\d+)\b", t):
            return reply("clarify", "What quantity would you like?")
        call(
            c.add_to_cart,
            dish_id=f.id,
            quantity=2 * f.quantity if t == "double it" else quantity(t),
            mode="set",
        )
    else:
        swap = t.startswith(("swap", "replace")) or t == "less spicy"
        old = None
        if swap:
            parts = re.split(r" for | with ", t, maxsplit=1)
            matches = [
                f
                for f in cart.items
                if any(
                    w in f.name.lower().split() for w in parts[0].split() if w in words
                )
            ]
            if not matches and len(cart.items) == 1:
                matches = cart.items
            if len(matches) != 1:
                return reply("clarify", "Which basket item should I replace?")
            old = matches[0]
            t = parts[-1]
        filters, q = parse(t)
        discovery = False
        if not filters and not old:
            filters = discover(t, names)
            discovery = bool(filters)
        if not filters:
            return reply(
                "clarify", "What dish, cuisine or spice level are you in the mood for?"
            )
        if old:
            q = old.quantity
            if "less spicy" in t:
                filters["max_spice"] = old.spice_level - 1
        if not 1 <= q <= 100:
            raise ValueError("Choose 1–100 portions.")
        remaining = cart.budget - cart.total + (old.price * q if old else 0)
        if cart.items and (not old or len(cart.items) > 1):
            filters.setdefault("restaurant_id", cart.items[0].restaurant_id)
        cap = min(remaining, filters.pop("max_price", remaining))
        results = call(c.search_restaurants, **filters)
        options = [
            f
            for r in results.restaurants
            for f in r.matches
            if not old or f.id != old.id
        ]
        if (
            not options
            and q > 1
            and cap // q < min(d["price"] for d in c.dishes.values())
        ):
            return reply(
                "budget",
                f"No compatible match for {q} portions. You have ₹{cap // q} per portion. Orders above ₹2,000 require two approvals. Would you like a different dish?",
            )
        if not options:
            return reply(
                "refuse",
                "No match within your food preferences, budget and open restaurants. Try another dish.",
            )
        choices = [f for f in options if f.price * q <= cap]
        if not choices:
            cost = min(f.price for f in options) * q
            return reply(
                "budget",
                f"₹{cost} exceeds the available ₹{cap}. "
                + ("Above ₹2,000 needs two approvals. " if cost > 2000 else "")
                + "Would you like fewer portions?",
            )
        f = max(choices, key=lambda x: (x.rating, -x.eta_minutes, -x.price))
        if discovery or t.startswith(("show", "list", "find", "suggest", "search")):
            return reply(
                "suggest",
                " · ".join(
                    f"{x.id} {x.name} at {x.restaurant} ₹{x.price}" for x in choices[:4]
                ),
            )
        call(
            c.add_to_cart,
            dish_id=f.id,
            quantity=q,
            mode="swap" if old else "add",
            replace_id=old.id if old else "",
        )
    return show(call(c.preview_order))


def respond(text, ticket, invoke=None):
    trace = []
    try:
        return dialogue(text, ticket, trace, invoke)
    except ValueError as e:
        return dict(
            kind="clarify" if "?" in str(e) else "refuse",
            text=str(e),
            trace=trace,
            receipt=None,
        )
