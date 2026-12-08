"""Ragas: an LLM judges the retrieved context and the free-text answers (round 2).

    python -m app.evaluation.run_eval --ragas --label "whole-recipe k=2"

    context_precision  were the retrieved chunks relevant to the reference answer, and the relevant ones on top?
    context_recall     do the chunks hold everything the reference answer says? Low = retrieval missed something.
    faithfulness       is every claim in the agent's answer backed by the chunks? Low = the answer step made it up.

Each is 0..1. Only for questions that retrieved chunks: tool numbers are checked by exact match in scoring.py.
The judge is the agent's own model on Groq: one LLM for everything first (teacher). Judges favour long
answers, so compare ~5 scores with our own judgement before trusting them.
Judge answers are cached in results/ragas_cache: rerunning the same answers costs no Groq quota.
"""

import asyncio
import os

from openai import AsyncOpenAI
from ragas.cache import DiskCacheBackend
from ragas.llms import llm_factory
from ragas.metrics.collections import ContextPrecisionWithReference, ContextRecall, Faithfulness

from app.agent.graph import MODEL
from app.contracts import AgentResult, TestQuestion
from app.evaluation.questions import ROOT


async def _judge_all(pairs: list[tuple[TestQuestion, AgentResult, dict]]) -> None:
    # max_retries: the Groq client waits out 429s (8K tokens a minute), so no pause is needed here.
    # max_tokens: gpt-oss reasons before it writes the JSON, and Ragas' default 1,024 can cut it off.
    # Groq's OpenAI-compatible endpoint: Ragas' instructor adapter rejects the groq client itself.
    client = AsyncOpenAI(api_key=os.environ["GROQ_API_KEY"], base_url="https://api.groq.com/openai/v1", max_retries=10)
    llm = llm_factory(MODEL, provider="openai", client=client,
                      cache=DiskCacheBackend(str(ROOT / "results" / "ragas_cache")),
                      temperature=0, reasoning_effort="low", max_tokens=4096)
    precision, recall, faithful = ContextPrecisionWithReference(llm=llm), ContextRecall(llm=llm), Faithfulness(llm=llm)
    todo = [(q, result, row) for q, result, row in pairs if result["chunks"]]
    for n, (q, result, row) in enumerate(todo, start=1):
        print(f"[judge {n}/{len(todo)}] {q['id']}", flush=True)
        question, reference, chunks = q["question"], q["expected_answer"], [c["text"] for c in result["chunks"]]
        jobs = {
            "context_precision": precision.ascore(user_input=question, reference=reference, retrieved_contexts=chunks),
            "context_recall": recall.ascore(user_input=question, reference=reference, retrieved_contexts=chunks),
            "faithfulness": faithful.ascore(user_input=question, response=result["answer"], retrieved_contexts=chunks),
        }
        for name, job in jobs.items():
            try:
                row[name] = round((await job).value, 3)
            except Exception as error:  # a judge that returns bad JSON shouldn't stop the run; the cell stays empty
                print(f"  {name} failed: {type(error).__name__}: {error}", flush=True)


def judge(pairs: list[tuple[TestQuestion, AgentResult, dict]]) -> None:
    """Adds the Ragas columns to each score row (in place). Questions without chunks keep them empty."""
    asyncio.run(_judge_all(pairs))
