# The main entities defined of the application

import json, math, os, secrets, sqlite3, time
from contextvars import ContextVar
from contextlib import contextmanager, closing
from typing import Literal
from typing import Any
from pydantic import BaseModel, Field, ConfigDict


def catalogue(name: str) -> dict[str, dict[str, Any]]:
    # name of the restaurants and `get` is a property of dict
    return {x["id"]: x for x in json.load(open(f"data/{name}.json"))}


restaurants = catalogue("restaurants")
for r in restaurants.values():
    r.pop("description")
dishes = catalogue("dishes")
cities = {r["city"] for r in restaurants.values()}
allergens = {a for d in dishes.values() for a in d["allergens"]}
user = ContextVar("user")

# we use postgres for the 
DB = os.getenv("DB", "twiggy.db")


@contextmanager
def transaction():
    with closing(sqlite3.connect(DB, timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN IMMEDIATE")
        yield db


with transaction() as db:
    db.executescript("""
 CREATE TABLE IF NOT EXISTS users(
 id INTEGER PRIMARY KEY, email TEXT UNIQUE, password TEXT, profile TEXT,
 cart TEXT DEFAULT '{}', ticket TEXT, expiry REAL, second INTEGER DEFAULT 0);
 CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, uid INTEGER, expires REAL);
 CREATE TABLE IF NOT EXISTS orders(
 id TEXT PRIMARY KEY, uid INTEGER, receipt TEXT, created REAL, cancelled INTEGER DEFAULT 0);
 CREATE INDEX IF NOT EXISTS history ON orders(uid,created);
 """)


class Profile(BaseModel):
    city: str
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]

    # allergy prone foods, can be kept optional
    allergens: list[str] = []
    budget: int = Field(default=500, gt=0)
    address: str = Field(default="City centre", min_length=1, max_length=300)

    # location coordinates
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @classmethod
    def city_check(cls, v):
        v = v.strip().title().replace("Bangalore", "Bengaluru")
        if v not in cities:
            raise ValueError("Unsupported city")
        return v

    @classmethod
    def normalize(cls, values):
        result = set()
        for raw in values:
            a = raw.strip().lower().replace(" ", "_").replace("-", "_")
            a = {"milk": "dairy", "soya": "soy", "nuts": "nut"}.get(a, a)
            if a == "nut":
                result.update(["tree_nut", "peanut"])
                continue
            if a.endswith("s"):
                a = a[:-1]
            if a not in allergens:
                raise ValueError("Unknown allergen: " + a)
            result.add(a)
        return sorted(result)


def account(db):
    row = db.execute("SELECT * FROM users WHERE id=?", (user.get(),)).fetchone()
    return row, Profile.model_validate_json(row["profile"]), json.loads(row["cart"])


class Dish(BaseModel):
    id: str
    restaurant_id: str
    restaurant: str
    name: str
    price: int
    # assumed data, which found on the app
    rating: float
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    prep_minutes: int # approx value here
    eta_minutes: int # time of arrival
    quantity: int = 1


class Restaurant(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    matches: list[Dish]


class Search(BaseModel):
    restaurants: list[Restaurant]


class Receipt(BaseModel):
    items: list[Dish]
    total: int
    address: str
    budget: int
    eta_minutes: int
    confirmation_id: str | None = None
    expires_at: float | None = None
    requires_second_confirmation: bool = False
    order_id: str | None = None
    status: str | None = None
    message: str = ""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def safe(d, p):
    return (
        (
            p.diet == "nonveg"
            or d["veg_type"] == "veg"
            or (p.diet == "eggetarian" and d["veg_type"] == "egg")
        )
        and (p.diet != "jain" or d["jain_friendly"])
        and not set(d["allergens"]).intersection(p.allergens)
    )


def origin(city):
    local = [r for r in restaurants.values() if r["city"] == city]
    return tuple(sum(r[k] for r in local) / len(local) for k in ("lat", "lng"))


centres = {city: origin(city) for city in cities}


def item(d, p, q=1):
    r = restaurants[d["restaurant_id"]]
    lat, lng = centres[p.city] if p.lat is None or p.lng is None else (p.lat, p.lng)
    km = 111.2 * math.hypot(
        lat - r["lat"], (lng - r["lng"]) * math.cos(math.radians(lat))
    )
    return Dish(
        **d,
        restaurant=r["name"],
        quantity=q,
        eta_minutes=d["prep_minutes"] + math.ceil(2 * km),
    )


def search_restaurants(
    query: str = "",
    cuisine: str = "",
    veg: bool = False,
    max_price: int | None = None,
    min_rating: float = 0,
    max_eta: int | None = None,
    restaurant_id: str = "",
    min_spice: int = 1,
    max_spice: int = 5,
    exclude: list[str] | None = None,
    jain: bool = False,
) -> Search:
    """Open local restaurants with compatible dishes. Price per item, rating of restaurant, ETA in minutes. Query matches name or dish."""
    with transaction() as db:
        _, p, _ = account(db)
    groups = {}
    for d in dishes.values():
        r = restaurants[d["restaurant_id"]]
        if not r["is_open"] or r["city"] != p.city or r["rating"] < min_rating:
            continue
        if restaurant_id and r["id"] != restaurant_id:
            continue
        if cuisine.lower() not in r["cuisine"].lower():
            continue
        if query.lower() not in (r["name"] + " " + d["name"]).lower():
            continue
        if (
            not safe(d, p)
            or (veg and d["veg_type"] != "veg")
            or (jain and not d["jain_friendly"])
        ):
            continue
        if set(exclude or []).intersection(d["allergens"]):
            continue
        if not min_spice <= d["spice_level"] <= max_spice:
            continue
        if d["price"] > min(p.budget, max_price if max_price is not None else p.budget):
            continue
        food = item(d, p)
        if max_eta is not None and food.eta_minutes > max_eta:
            continue
        groups.setdefault(r["id"], []).append(food)
    return Search(
        restaurants=[
            Restaurant(
                **restaurants[k], matches=sorted(v, key=lambda f: (-f.rating, f.price))
            )
            for k, v in groups.items()
        ]
    )


def get_menu(restaurant_id: str) -> Restaurant:
    """Return compatible dishes for a local restaurant and its open flag."""
    with transaction() as db:
        _, p, _ = account(db)
    r = restaurants.get(restaurant_id)
    require(r and r["city"] == p.city, "Restaurant unavailable in this city")
    return Restaurant.model_validate(
    {
        **r,
        "matches": [
            item(d, p)
            for d in dishes.values()
            if d["restaurant_id"] == restaurant_id and safe(d, p)
        ],
        "extra_field": "some_value",
    }
)



def receipt(cart, p):
    items = []
    for key, q in cart.items():
        require(key in dishes and 1 <= q <= 100, "Invalid dish or quantity")
        d = dishes[key]
        r = restaurants[d["restaurant_id"]]
        require(safe(d, p), "Blocked by diet or allergy settings")
        require(r["city"] == p.city and r["is_open"], "Closed or outside delivery city")
        items.append(item(d, p, q))
    require(
        len({f.restaurant_id for f in items}) <= 1,
        "Clear cart before changing restaurants",
    )
    total = sum(f.price * f.quantity for f in items)
    require(
        total <= p.budget,
        f"₹{total} exceeds ₹{p.budget} budget. "
        + ("Two confirmations also required above ₹2,000." if total > 2000 else ""),
    )
    return Receipt(
        items=items,
        total=total,
        address=p.address,
        budget=p.budget,
        eta_minutes=max((f.eta_minutes for f in items), default=0),
    )


def save(db, cart):
    db.execute(
        "UPDATE users SET cart=?,ticket=NULL,second=0 WHERE id=?",
        (json.dumps(cart), user.get()),
    )


def add_to_cart(
    dish_id: str,
    quantity: int = 1,
    mode: Literal["add", "set", "swap", "clear"] = "add",
    replace_id: str = "",
) -> Receipt:
    """Add units, set absolute quantity (zero removes), swap replace_id for dish_id or clear (dish_id empty). Invalidates previews."""
    with transaction() as db:
        _, p, c = account(db)
        if mode == "clear":
            c = {}
        else:
            if mode == "swap":
                require(replace_id in c, "Missing item to swap")
                del c[replace_id]
            if mode == "set" and quantity == 0:
                require(dish_id in c, "Item missing")
                del c[dish_id]
            else:
                require(quantity > 0, "Positive quantity required")
                c[dish_id] = quantity + (0 if mode == "set" else c.get(dish_id, 0))
        result = receipt(c, p)
        save(db, c)
        return result


def view_cart() -> Receipt:
    """Current user's live basket."""
    with transaction() as db:
        _, p, c = account(db)
        return receipt(c, p)


def issue(db, result, second=False):
    result.confirmation_id = secrets.token_urlsafe(24)
    result.expires_at = time.time() + 300
    result.requires_second_confirmation = result.total > 2000
    result.message = "Confirm again above ₹2,000" if second else "Review and confirm"
    db.execute(
        "UPDATE users SET ticket=?,expiry=?,second=? WHERE id=?",
        (result.confirmation_id, result.expires_at, second, user.get()),
    )
    return result


def preview_order() -> Receipt:
    """Show receipt and issue one-use id valid five minutes. Ask user before placing."""
    with transaction() as db:
        _, p, c = account(db)
        require(c, "Cart is empty")
        return issue(db, receipt(c, p))


stages = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def place_order(confirmation_id: str) -> Receipt:
    """Only after explicit approval. Above ₹2000 ask again and submit the NEW id."""
    with transaction() as db:
        row, p, c = account(db)
        require(
            confirmation_id
            and confirmation_id == row["ticket"]
            and time.time() < row["expiry"],
            "Invalid or expired preview. Preview again.",
        )
        result = receipt(c, p)
        if result.total > 2000 and not row["second"]:
            return issue(db, result, True)
        result.order_id = secrets.token_hex(8)
        result.status = stages[0]
        db.execute(
            "INSERT INTO orders VALUES(?,?,?,?,0)",
            (result.order_id, user.get(), result.model_dump_json(), time.time()),
        )
        save(db, {})
        return result


def history(order_id, cancel=False):
    with transaction() as db:
        row = db.execute(
            "SELECT * FROM orders WHERE uid=? AND (?='' OR id=?) ORDER BY created DESC LIMIT 1",
            (user.get(), order_id, order_id),
        ).fetchone()
        require(row, "No matching order")
        result = Receipt.model_validate_json(row["receipt"])
        i = max(0, min(4, int((time.time() - row["created"]) // 15)))
        if cancel:
            require(i < 2 and not row["cancelled"], "Cancellation unavailable")
            db.execute("UPDATE orders SET cancelled=1 WHERE id=?", (row["id"],))
        result.status = "CANCELLED" if cancel or row["cancelled"] else stages[i]
        return result


def track_order(order_id: str = "") -> Receipt:
    """Track by id or omit for latest order."""
    return history(order_id)


def cancel_order(order_id: str) -> Receipt:
    """Cancel your order before preparation starts."""
    require(order_id, "Order id required")
    return history(order_id, True)


operations = [
    search_restaurants,
    get_menu,
    add_to_cart,
    view_cart,
    preview_order,
    place_order,
    track_order,
    cancel_order,
]
