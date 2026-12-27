import asyncio, hashlib, hmac, json, secrets, time, inspect, os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Body
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field
import commerce as c
from agent import respond
from anyio import from_thread
from mcp.server.mcpserver.exceptions import ToolError

hosts = os.getenv("PUBLIC_HOST", "")
security = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=["localhost:*", "127.0.0.1:*", "[::1]:*"]
    + ([hosts] if hosts else []),
    allowed_origins=["http://localhost:*", "http://127.0.0.1:*"]
    + (["https://" + hosts] if hosts else []),
)

server = MCPServer("Twiggy")

for fn in c.operations:
    server.add_tool(fn)

remote = server.streamable_http_app(
    stateless_http=True,
    json_response=True,
    transport_security=security
)


@asynccontextmanager
async def lifespan(app):
    async with server.session_manager.run():
        yield


app = FastAPI(title="Twiggy", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"))


@app.get("/")
def home():
    return FileResponse("static/index.html")


@app.get("/api/options")
def options():
    return dict(cities=sorted(c.cities), allergens=sorted(c.allergens))


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


@app.middleware("http")
async def auth(request, call_next):
    path = request.url.path
    if path in (
        "/api/login",
        "/api/signup",
        "/api/eval/token",
        "/api/options",
    ) or not path.startswith(("/api", "/mcp")):
        return await call_next(request)
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    with c.transaction() as db:
        row = db.execute(
            "SELECT uid FROM sessions WHERE token=? AND expires>?",
            (digest(token), time.time()),
        ).fetchone()
    if not row or scheme.lower() != "bearer":
        return JSONResponse(
            {"detail": "Bearer token required"},
            401,
            headers={"WWW-Authenticate": "Bearer"},
        )
    ctx = c.user.set(row[0])
    try:
        return await call_next(request)
    finally:
        c.user.reset(ctx)


@app.exception_handler(ValueError)
async def invalid(request, e):
    return JSONResponse({"detail": str(e)}, 400)


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=200, pattern=r"^\S+@\S+$")
    password: str = Field(min_length=8, max_length=256)


class Signup(Credentials):
    profile: c.Profile


def encode(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=32768, r=8, p=1, maxmem=67108864
    ).hex()


def session(db, uid):
    token = secrets.token_urlsafe(32)
    db.execute(
        "INSERT INTO sessions VALUES(?,?,?)", (digest(token), uid, time.time() + 86400)
    )
    return {"token": token}


def create(profile, email=None, password=None):
    with c.transaction() as db:
        try:
            uid = db.execute(
                "INSERT INTO users(profile,email,password) VALUES(?,?,?)",
                (profile.model_dump_json(), email, password),
            ).lastrowid
        except c.sqlite3.IntegrityError:
            raise HTTPException(409, "Email already registered")
        return session(db, uid)


@app.post("/api/eval/token")
def evaluate(profile: c.Profile):
    return create(profile)


@app.post("/api/signup")
def signup(body: Signup):
    salt = secrets.token_hex(16)
    return create(
        body.profile, body.email.lower(), salt + ":" + encode(body.password, salt)
    )


@app.post("/api/login")
def login(body: Credentials):
    with c.transaction() as db:
        row = db.execute(
            "SELECT id,password FROM users WHERE email=?", (body.email.lower(),)
        ).fetchone()
    if row:
        salt, encoded = row["password"].split(":")
        if hmac.compare_digest(encoded, encode(body.password, salt)):
            with c.transaction() as db:
                return session(db, row["id"])
    raise HTTPException(401, "Invalid credentials")


@app.post("/api/logout")
def logout():
    with c.transaction() as db:
        db.execute("DELETE FROM sessions WHERE uid=?", (c.user.get(),))
    return {"ok": True}


@app.get("/api/profile")
def profile():
    with c.transaction() as db:
        return c.account(db)[1]


@app.put("/api/profile")
def update(body: c.Profile):
    with c.transaction() as db:
        c.save(db, {})
        db.execute(
            "UPDATE users SET profile=? WHERE id=?",
            (body.model_dump_json(), c.user.get()),
        )
    return body


# Use the same signatures for the REST JSON body and MCP schema.
def endpoint(fn):
    def route(**kwargs):
        return fn(**kwargs)

    sig = inspect.signature(fn)
    route.__signature__ = sig.replace(
        parameters=[
            p.replace(
                default=Body(... if p.default is p.empty else p.default, embed=True)
            )
            for p in sig.parameters.values()
        ]
    )
    route.__name__ = fn.__name__
    return route


for fn in c.operations:
    app.post("/api/" + fn.__name__)(endpoint(fn))


def invoke(fn, arguments):
    # """Dispatch through MCPServer in-process from the FastAPI worker thread."""
    # try:
    #     _, structured = from_thread.run(server.call_tool, fn.__name__, arguments)
    # except ToolError as error:
    #     raise ValueError(str(error)) from error
    # return inspect.signature(fn).return_annotation.model_validate(structured)
    try:
        result = from_thread.run(
        server.call_tool,
        fn.__name__,
        arguments
        )
    except ToolError as e:
        raise ValueError(str(e)) from e

    if result.is_error:
        raise ValueError(
            result.content[0].text
            if result.content
            else "MCP tool execution failed"
        )


    if result.structured_content is None:
        raise ValueError("MCP returned no structured content")

    response_model = inspect.signature(fn).return_annotation

    return response_model.model_validate(
        result.structured_content
    )


class Turn(BaseModel):
    text: str = Field(min_length=1, max_length=600)
    confirmation_id: str = ""


@app.post("/api/chat")
def chat(body: Turn):
    result = respond(body.text, body.confirmation_id, invoke)

    async def stream():
        for call in result["trace"]:
            yield json.dumps({"call": call}) + "\n"
        for word in result["text"].split():
            yield json.dumps({"word": word + " "}) + "\n"
            await asyncio.sleep(0.012)
        yield json.dumps({"done": result}) + "\n"

    return StreamingResponse(
        stream(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
    )


@app.get("/api/events/{order_id}")
async def events(order_id: str):
    async def updates():
        previous = None
        while True:
            status = c.track_order(order_id).status
            if status != previous:
                yield f"data: {status}\n\n"
            previous = status
            if status in ("DELIVERED", "CANCELLED"):
                break
            await asyncio.sleep(1)

    c.track_order(order_id)
    return StreamingResponse(
        updates(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )


app.router.routes.extend(remote.routes)
