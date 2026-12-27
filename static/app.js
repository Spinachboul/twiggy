const $ = (id) => document.getElementById(id);
let token = sessionStorage.token || "",
  ticket = "",
  login = false,
  busy = false;
async function api(path, data, method, signal) {
  const r = await fetch("/api/" + path, {
    method: method || (data ? "POST" : "GET"),
    headers: {
      Authorization: "Bearer " + token,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(data),
    signal,
  });
  if (!r.ok) {
    const e = await r.json();
    throw Error(typeof e.detail === "string" ? e.detail : e.detail[0].msg);
  }
  return r.headers.get("content-type").includes("application/json")
    ? r.json()
    : r.body.pipeThrough(new TextDecoderStream());
}
function node(parent, tag, text) {
  const el = document.createElement(tag);
  el.textContent = text;
  parent.append(el);
  return el;
}
function say(text, mine = false) {
  const el = node($("log"), "article", text);
  if (mine) el.className = "mine";
  scrollLog();
  return el;
}
function scrollLog() {
  $("log").scrollTop = $("log").scrollHeight;
}
async function refresh() {
  const c = await api("view_cart", {});
  $("basket").textContent = c.items.length
    ? ""
    : "Your next meal starts in chat.";
  for (const f of c.items)
    node(
      $("basket"),
      "div",
      f.quantity +
        " × " +
        f.name +
        " · ₹" +
        f.price * f.quantity +
        " — " +
        f.restaurant +
        " · spice " +
        f.spice_level +
        "/5",
    );
  $("total").textContent = "₹" + c.total + " / ₹" + c.budget;
  $("checkout").disabled = !c.items.length;
}
async function enter() {
  const p = await api("profile");
  for (const key of ["city", "address", "budget", "lat", "lng"])
    $(key).value = p[key] ?? "";
  $("food").value = p.diet;
  for (const el of document.querySelectorAll("#allergy input"))
    el.checked = p.allergens.includes(el.value);
  $("locationLabel").textContent = p.city.toUpperCase() + " • " + p.address;
  $("diet").textContent =
    p.diet +
    " · " +
    (p.allergens.length
      ? "Excluding " + p.allergens.join(", ")
      : "No exclusions");
  $("shop").hidden = $("account").hidden = false;
  $("credentials").hidden = true;
  $("email").disabled = $("password").disabled = true;
  $("prefs").hidden = $("closeBtn").hidden = false;
  $("submit").textContent = "Save changes";
  $("toggle").textContent = "Log out";
  $("title").textContent = "Preferences";
  $("settings").close();
  ticket = "";
  await refresh();
  if (!$("log").children.length)
    say(
      "Tell me a dish, budget or craving. I’ll show you the basket before ordering.",
    );
}
$("profileForm").onsubmit = async (e) => {
  e.preventDefault();
  const profile = {
    city: $("city").value,
    address: $("address").value,
    diet: $("food").value,
    budget: +$("budget").value,
    allergens: Array.from(
      document.querySelectorAll("#allergy :checked"),
      (el) => el.value,
    ),
  };
  for (const k of ["lat", "lng"]) if ($(k).value) profile[k] = +$(k).value;
  try {
    if (token) await api("profile", profile, "PUT");
    else
      token = sessionStorage.token = (
        await api(login ? "login" : "signup", {
          email: $("email").value,
          password: $("password").value,
          profile,
        })
      ).token;
    await enter();
  } catch (err) {
    $("error").textContent = err.message;
  }
};
$("toggle").onclick = async () => {
  if (token) {
    await api("logout", {});
    sessionStorage.clear();
    location.reload();
    return;
  }
  login = !login;
  $("prefs").hidden = login;
  $("submit").textContent = login ? "Log in" : "Create account";
  $("toggle").textContent = login ? "Sign up" : "Log in";
  $("error").textContent = "";
};
$("settings").oncancel = (e) => {
  if (!token) e.preventDefault();
};
$("account").onclick = () => $("settings").showModal();
$("closeBtn").onclick = () => {
  enter();
};
async function watch(id) {
  const stream = await api("events/" + id);
  let buffer = "";
  for await (const chunk of stream) {
    buffer += chunk;
    const parts = buffer.split("\n\n");
    buffer = parts.pop();
    for (const line of parts)
      say("Order " + id + " · " + line.slice(6).replaceAll("_", " "));
  }
}
async function send(text) {
  if (busy || !text.trim()) return;
  busy = true;
  say(text, true);
  $("message").value = "";
  const trace = node($("log"), "details", ""),
    summary = node(trace, "summary", "Working…");
  const output = say("");
  const key = ticket;
  ticket = "";
  try {
    const stream = await api("chat", { text, confirmation_id: key });
    let buffer = "",
      calls = [];
    for await (const chunk of stream) {
      buffer += chunk;
      const lines = buffer.split("\n");
      buffer = lines.pop();
      for (const line of lines) {
        const event = JSON.parse(line);
        if (event.call) {
          calls.push(event.call.tool);
          summary.textContent = calls.join(" → ");
          node(
            trace,
            "p",
            event.call.tool + " " + JSON.stringify(event.call.args),
          );
        }
        if (event.word) output.textContent += event.word;
        if (event.done) {
          const a = event.done;
          if (!calls.length) trace.remove();
          if (a.kind === "preview") ticket = a.receipt.confirmation_id;
          if (a.kind === "placed")
            watch(a.receipt.order_id).catch(() =>
              say("Updates paused. Type track order."),
            );
          if ($("speak").checked && window.speechSynthesis)
            speechSynthesis.speak(new SpeechSynthesisUtterance(a.text));
        }
        scrollLog();
      }
    }
    await refresh();
  } catch (err) {
    output.textContent = err.message;
  } finally {
    busy = false;
  }
}
$("chat").onsubmit = (e) => {
  e.preventDefault();
  send($("message").value);
};
for (const btn of document.querySelectorAll(".chips button"))
  btn.onclick = () => send(btn.textContent);
$("checkout").onclick = () => send("preview");
$("clear").onclick = () => send("clear cart");
const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
$("mic").hidden = !Speech;
$("mic").onclick = () => {
  const recognizer = new Speech();
  recognizer.lang = "en-IN";
  recognizer.onresult = (e) => {
    $("message").value = e.results[0][0].transcript;
  };
  recognizer.onerror = () =>
    say("Microphone unavailable. Please type your request.");
  recognizer.start();
};
async function init() {
  const options = await api("options");
  for (const city of options.cities) node($("city"), "option", city);
  for (const a of options.allergens) {
    const label = node($("allergy"), "label", ""),
      box = node(label, "input", "");
    box.type = "checkbox";
    box.value = a;
    label.append(a);
  }
  if (token)
    try {
      await enter();
      return;
    } catch {
      token = "";
      sessionStorage.clear();
    }
  $("settings").showModal();
}
init();
