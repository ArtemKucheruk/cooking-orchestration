"""Streamlit UI. Simple on purpose; polish comes last.

    streamlit run app/ui/app.py

Shows the conversation, retrieved chunks, MCP tool calls and token/latency telemetry.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # so `app` imports work under streamlit

import streamlit as st

from app.agent.graph import agent

st.set_page_config(page_title="Lord of the Wings", layout="wide")
st.title("Lord of the Wings: Return of the Token")

if "history" not in st.session_state:
    st.session_state.history = []

chat_col, info_col = st.columns([2, 1])

with chat_col:
    for msg in st.session_state.history:
        st.chat_message(msg["role"]).write(msg["content"])

question = st.chat_input("Ask about a home recipe, a conversion or a substitute")
if question:
    result = agent(question)
    st.session_state.history += [
        {"role": "user", "content": question},
        {"role": "assistant", "content": result["answer"]},
    ]
    st.session_state.last = result
    st.rerun()

with info_col:
    last = st.session_state.get("last")
    if last:
        t = last["telemetry"]
        st.subheader(f"Route: {last['route']}")
        c1, c2, c3 = st.columns(3)
        c1.metric("Prompt tok", t["prompt_tokens"])
        c2.metric("Output tok", t["completion_tokens"])
        c3.metric("Latency", f"{t['latency_ms']:.0f} ms")
        with st.expander(f"Retrieved chunks ({len(last['chunks'])})", expanded=True):
            for c in last["chunks"]:
                st.caption(f"{c['recipe_id']} / {c['section']} · score {c['score']:.2f}")
                st.text(c["text"])
        with st.expander(f"MCP tool calls ({len(last['tool_calls'])})", expanded=True):
            for call in last["tool_calls"]:
                st.json(call)
