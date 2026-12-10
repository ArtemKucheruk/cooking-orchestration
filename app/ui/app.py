"""Streamlit UI: the cooking assistant as an answer page, in the journal look.

    streamlit run app/ui/app.py

Start: one big question box under the cover. Each question then becomes a section:
the question as a headline, the sources it used, the answer, food-shaped tool results
and "Ask next" suggestions. "Sources and details" under each answer shows the retrieved
chunks, the MCP tool calls and the telemetry, as the brief asks.

"Live agent" (default) runs app/agent/graph.py on Groq and saves each answer to
data/demo_answers.json. "Recorded answers" replays those, for a demo without Groq.
"""

import base64
import csv
import html
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # so `app` imports work under streamlit

import streamlit as st
import yaml

UI_DIR = Path(__file__).parent
DATA_DIR = UI_DIR.parents[1] / "data"
RECORDED = DATA_DIR / "demo_answers.json"  # question -> AgentResult, written by Live mode

# Shown as example buttons: (label, question)
EXAMPLES = [
    ("From our recipes", "How long does chapati dough rest before rolling?"),
    ("Find a dish", "Which of our dishes are vegan and ready in under 30 minutes?"),
    ("Swap an ingredient", "I can't find sukuma wiki in Belgium. What can I use instead?"),
    ("Scale a recipe", "The pilau is for 6 people. How much rice and beef do I need for 2?"),
    ("Convert a measure", "How many grams is 3 cups of flour?"),
    ("From Bulgaria", "What can I use instead of sirene for banitsa?"),
]

st.set_page_config(page_title="Lord of the Wings", page_icon="🍗", layout="wide", initial_sidebar_state="collapsed")
st.markdown(f"<style>{(UI_DIR / 'style.css').read_text()}</style>", unsafe_allow_html=True)
st.session_state.setdefault("history", [])  # one dict per answer: question, result, source
history = st.session_state.history


def ask(question: str) -> None:
    st.session_state.pending = question


def clear() -> None:
    st.session_state.history = []


def esc(value: object) -> str:
    return html.escape(str(value))


def stream_words(text: str):
    for word in text.split(" "):
        yield word + " "
        time.sleep(0.018)


def with_section(chunk: dict) -> str:
    """ "Banitsa · method", or only the title for a whole-recipe chunk (section "all", D6)."""
    return chunk["title"] if chunk["section"] == "all" else f'{chunk["title"]} · {chunk["section"]}'


def amount(item: dict) -> str:
    return f'{item["amount"]:g} {item.get("unit", "")}'.strip()


def tool_card(call: dict) -> str:
    """A food-shaped card for each tool result; unknown shapes fall back to plain lines."""
    if call["error"]:
        return f'<div class="rich err-card"><b>{esc(call["name"])}</b> didn\'t work: {esc(call["error"])}</div>'
    args, res = call["args"], call["result"]
    try:
        if call["name"] == "scale_recipe":
            rows = "".join(f'<div class="row"><span>{esc(i["name"])}</span><span class="amt">{esc(amount(i))}</span></div>'
                           + (f'<div class="sub">{esc(i["note"])}</div>' if i.get("note") else "") for i in res)
            return (f'<div class="rich"><div class="rich-k">Scaled from {args["from_servings"]:g} to '
                    f'{args["to_servings"]:g} people</div>{rows}</div>')
        if call["name"] == "convert_units":
            source = f'{args["amount"]:g} {args["from_unit"]} {args.get("ingredient") or ""}'.strip()
            return f'<div class="rich"><div class="big">{esc(amount(res))}</div><div class="big-sub">{esc(source)}</div></div>'
        if call["name"] == "find_substitute":
            swaps = "".join(f'<div class="swap"><b>{esc(s["substitute"])}</b><span class="store">{esc(s["store"])}</span>'
                            f'<span>{esc(s["note"])}</span></div>' for s in res)
            return f'<div class="rich"><div class="rich-k">Buy this in Belgium</div><div class="swaps">{swaps}</div></div>'
    except (KeyError, TypeError):  # the real tool returned another shape: show it plainly below
        pass
    return f'<div class="rich"><div class="rich-k">{esc(call["name"])}</div><div class="d-line">{esc(json.dumps(res, ensure_ascii=False))}</div></div>'


@st.cache_data
def load_recipes() -> dict:
    """Our recipe files from data/recipes: front matter plus sections, by recipe id."""
    recipes = {}
    for path in sorted((DATA_DIR / "recipes").glob("*.md")):
        if path.name.startswith("_"):
            continue
        _, front, body = path.read_text(encoding="utf-8").split("---", 2)
        recipe = yaml.safe_load(front)
        recipe["sections"] = {name.strip().lower(): text.strip() for name, _, text in
                              (block.partition("\n") for block in re.split(r"^## ", body, flags=re.M)[1:])}
        recipes[recipe["id"]] = recipe
    return recipes


@st.cache_data
def substitutes() -> dict:
    """Ingredient name (home name, normal name or alias) -> what to buy in Belgium, from data/substitutes.csv."""
    lookup = {}
    with open(DATA_DIR / "substitutes.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            for name in [row["home_ingredient"], row["canonical_name"], *row["aliases"].split(";")]:
                if name.strip():
                    lookup[name.strip().lower()] = row["substitute_in_belgium"]
    return lookup


def ingredients_card(recipe_id: str) -> str:
    """The full ingredient list of the recipe an answer came from, with the Belgian swap under hard-to-find items."""
    recipe = load_recipes().get(recipe_id)
    if not recipe:  # e.g. a teammate's recipe that isn't in data/recipes yet
        return ""
    swaps, rows = substitutes(), []
    for line in recipe["sections"].get("ingredients", "").splitlines():
        if not (line.startswith("- ") and "|" in line):
            continue
        parts = [p.strip() for p in line[2:].split("|")]
        note = f" <i>{esc(parts[2])}</i>" if len(parts) > 2 else ""
        rows.append(f'<div class="row"><span>{esc(parts[1])}{note}</span><span class="amt">{esc(parts[0])}</span></div>')
        if parts[1].lower() in swaps:
            rows.append(f'<div class="sub">In Belgium: {esc(swaps[parts[1].lower()])}</div>')
    return (f'<div class="rich"><div class="rich-k">Ingredients · {esc(recipe["title"])} · serves {recipe["servings"]}</div>'
            f'{"".join(rows)}</div>')


def meta_line(tel: dict) -> str:
    tokens = tel["prompt_tokens"] + tel["completion_tokens"]
    return f'<div class="meta">{tel["latency_ms"] / 1000:.1f} s · {tokens:,} tokens</div>'


def details_html(result: dict) -> str:
    tel = result["telemetry"]
    parts = [f'<div class="d-label">Route</div><div class="d-line">{esc(result["route"])}</div>']
    if result["chunks"]:
        parts.append('<div class="d-label">Retrieved chunks</div>')
        for rank, c in enumerate(result["chunks"], start=1):
            parts.append(f'<div class="d-chunk"><div class="d-head"><b>{rank}. {esc(with_section(c))}</b>'
                         f'<span>{esc(c["recipe_id"])} · score {c["score"]:.2f}</span></div>'
                         f'<details><summary>Show text</summary><div class="d-text">{esc(c["text"])}</div></details></div>')
    if result["tool_calls"]:
        parts.append('<div class="d-label">MCP tool calls</div>')
        parts += [f'<div class="d-line">{esc(call["name"])}({esc(json.dumps(call["args"], ensure_ascii=False))})'
                  f'{" → error" if call["error"] else ""}</div>' for call in result["tool_calls"]]
    latency, ttft = tel["latency_ms"], tel["ttft_ms"]
    wait = f'<div class="w" style="width:{min(ttft / latency * 100, 100):.1f}%"></div>' if ttft else ""
    first = f"first token {ttft:.0f} ms" if ttft else "no first-token time (not streamed)"
    parts.append(f'<div class="d-label">Telemetry</div><div class="tl">{wait}<div class="g"></div></div>'
                 f'<div class="tl-row"><span>{first}</span><span>total {latency / 1000:.2f} s</span></div>'
                 f'<div class="tl-row"><span>{tel["prompt_tokens"]:,} prompt + {tel["completion_tokens"]:,} output tokens</span>'
                 f'<span>{esc(tel["model"])}</span></div>')
    return "".join(parts)


def recorded() -> dict:
    return json.loads(RECORDED.read_text(encoding="utf-8")) if RECORDED.exists() else {}


def run_agent(question: str, source: str) -> dict | None:
    """Ask the live agent (and record its answer), or replay a recorded one; keep it in the history."""
    if source == "Recorded answers":
        result = recorded().get(question)
        if result is None:
            st.warning("No recorded answer for this question. Recorded mode only knows questions asked "
                       "before in Live mode: try one of the example buttons.")
            return None
    else:
        try:
            with st.spinner("Cooking up an answer…"):
                # imported only here: the real agent connects to Groq when it loads (needs a key in .env)
                from app.agent.graph import agent as live_agent
                result = live_agent(question)
        except Exception as error:  # the live agent can fail (no key, Groq down, rate limit)
            st.error(f"Something went wrong in the kitchen: {error}. "
                     "Switch to \"Recorded answers\" in the sidebar to replay earlier answers.")
            return None
        # ponytail: one JSON file rewritten per answer; fine for a demo, not for many users
        RECORDED.write_text(json.dumps(recorded() | {question: result}, indent=1, ensure_ascii=False, default=str),
                            encoding="utf-8")
    history.append({"question": question, "result": result, "source": source})
    return result


def unasked(limit: int) -> list[tuple[int, str]]:
    asked = {turn["question"] for turn in history}
    return [(i, q) for i, (_, q) in enumerate(EXAMPLES) if q not in asked][:limit]


def section(turn: dict, i: int, stream: bool = False) -> None:
    """One question as an article: headline, sources, answer, tool results, details, ask next."""
    result = turn["result"]
    with st.container(key=f"ans-{i}"):
        st.markdown(f'<div class="q-title">{esc(turn["question"])}</div>', unsafe_allow_html=True)
        cards = [f'<div class="srccard"><b>{esc(c["title"])}</b><span>{"" if c["section"] == "all" else esc(c["section"]) + " · "}{c["score"]:.2f}</span></div>'
                 for c in result["chunks"][:4]]
        cards += [f'<div class="srccard tool"><b>{esc(call["name"])}</b><span>kitchen tool</span></div>'
                  for call in result["tool_calls"]]
        if cards:
            st.markdown(f'<div class="a-label">Sources</div><div class="srcrow">{"".join(cards)}</div>', unsafe_allow_html=True)
        st.markdown('<div class="a-label">Answer</div>', unsafe_allow_html=True)
        if stream:
            st.write_stream(stream_words(result["answer"]))
        else:
            st.write(result["answer"])
        cards = "".join(tool_card(call) for call in result["tool_calls"])
        if result["chunks"]:
            cards += ingredients_card(result["chunks"][0]["recipe_id"])
        if cards:
            st.markdown(cards, unsafe_allow_html=True)
        st.markdown(meta_line(result["telemetry"]), unsafe_allow_html=True)
        with st.expander("Sources and details"):
            st.markdown(details_html(result), unsafe_allow_html=True)
    if i == len(history) - 1:
        next_up = unasked(3)
        if next_up:
            st.markdown('<div class="a-label">Ask next</div>', unsafe_allow_html=True)
            with st.container(key=f"asknext-{i}"):
                for j, q in next_up:
                    st.button(q, key=f"next-{i}-{j}", on_click=ask, args=(q,), width="stretch")


# ---------- Sidebar: settings and session telemetry ----------
with st.sidebar:
    st.markdown("### Settings")
    source = st.segmented_control("Data", ["Live agent", "Recorded answers"], default="Live agent", required=True)
    st.caption("Live agent = app/agent/graph.py on Groq; every answer is also saved. "
               "Recorded answers = those saved real answers, replayed without Groq (for the demo).")
    st.markdown("### This session")
    session_box = st.container()  # filled at the end, after this run's answer is added

# ---------- Masthead ----------
with st.container(key="topbar"):
    left, right = st.columns([4, 1], vertical_alignment="bottom")
    dot = "live" if source == "Live agent" else ""
    left.markdown(f'<div class="mast"><b>Lord of the Wings</b><small>Taste of Home Abroad · Deep Fried Learning'
                  f'<i class="{dot}"></i>{esc(source)}</small></div>', unsafe_allow_html=True)
    if history:
        with right, st.container(key="newchat"):
            st.button("New question", on_click=clear, width="stretch")

# ---------- Cover with the big question box, then one section per question ----------
cover = st.empty()  # cleared once the first question is asked
hero_q = None
if not history:
    photo = base64.b64encode((UI_DIR / "hero-table.webp").read_bytes()).decode()
    with cover.container(key="hero"):
        st.markdown(
            '<header class="cover"><p class="edition">From our kitchens</p>'
            '<h1>What are we <i>cooking</i> tonight?</h1>'
            '<p class="lede">Recipes from home in Kenya, Bulgaria and Ukraine, with shopping notes for Belgium.</p>'
            f'<figure><img src="data:image/webp;base64,{photo}" '
            'alt="Kenyan pilau with kachumbari, Bulgarian banitsa and Ukrainian varenyky on one table">'
            '<figcaption>Pilau from Kenya · banitsa from Bulgaria · varenyky from Ukraine</figcaption></figure></header>',
            unsafe_allow_html=True,
        )
        hero_q = st.chat_input("Ask about a dish, a swap or a measurement…", key="hero_q")
        st.markdown('<div class="chips-label">Or start with</div>', unsafe_allow_html=True)
        cols = st.columns(3)
        for i, (label, example) in enumerate(EXAMPLES):
            cols[i % 3].button(label, key=f"chip-{i}", on_click=ask, args=(example,), help=example, width="stretch")

for i, turn in enumerate(history):
    section(turn, i)

# the next-question box sits at the bottom as soon as there is (or is about to be) an answer
follow_q = None
if history or hero_q or "pending" in st.session_state:
    follow_q = st.chat_input("Ask another question…", key="follow_q")  # no chat memory: each question stands alone
question = hero_q or follow_q or st.session_state.pop("pending", None)
if question:
    cover.empty()
    if run_agent(question, source):
        section(history[-1], len(history) - 1, stream=True)

# ---------- Session totals (sidebar) ----------
with session_box:
    total_tokens = sum(h["result"]["telemetry"]["prompt_tokens"] + h["result"]["telemetry"]["completion_tokens"]
                       for h in history)
    avg_latency = sum(h["result"]["telemetry"]["latency_ms"] for h in history) / len(history) if history else 0
    c1, c2 = st.columns(2)
    c1.metric("Questions", len(history))
    c2.metric("Tokens", f"{total_tokens:,}")
    st.metric("Average latency", f"{avg_latency / 1000:.1f} s")
    if len(history) > 1:
        st.caption("Latency per question (ms)")
        st.bar_chart({"latency": [h["result"]["telemetry"]["latency_ms"] for h in history]}, color="#2c4a3b", height=140)
