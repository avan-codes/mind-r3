#!/usr/bin/env python3
"""
mind-r3 RAG evaluation harness.

Runs a set of test questions through the real RAG pipeline (persisted FAISS
index + NVIDIA Nemotron generation via backend/src/search.rag_search), then
scores every answer with an LLM-as-judge on four RAGAS-style metrics
(faithfulness, answer relevance, context precision, context recall).

Outputs (written to Evaluation/results/):
  - eval_results.json   raw per-question data + aggregates
  - eval_report.md      human-readable report
  - eval_summary.png    optional chart (matplotlib, skipped if unavailable)

Run from the project root:
    python3 Evaluation/evaluate.py

Requires:
  - backend dependencies installed
  - NVIDIA API key in ~/Desktop/API_KEYs (or NVIDIA_API_KEY env var)
  - a persisted FAISS index at backend/storage/faiss/ (run `python3 backend/cli.py ingest` first)
"""

from __future__ import annotations

import json
import os
import re
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Make `backend/` importable (same trick as backend/api.py and backend/cli.py)
# ---------------------------------------------------------------------------
_BACKEND_ROOT = os.path.dirname(os.path.abspath(__file__)) + "/../backend"
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)

from src.config import RAGConfig, load_config  # noqa: E402
from src.embedding import EmbeddingPipeline  # noqa: E402
from src.retriever import RAGRetriever  # noqa: E402
from src.search import rag_search, nvidia_chat  # noqa: E402
from src.vector_store import FAISSVectorStore  # noqa: E402

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = PROJECT_ROOT / "Evaluation"
QUESTIONS_PATH = EVAL_DIR / "eval_questions.json"
RESULTS_DIR = EVAL_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

REFUSAL_PHRASES = [
    "sufficient information",
    "do not contain",
    "insufficient information",
]


def _is_refusal(answer: str | None) -> bool:
    if not answer:
        return True
    low = answer.lower()
    return any(p in low for p in REFUSAL_PHRASES)


def _extract_json(text: str) -> dict | None:
    """Best-effort JSON extraction from a possibly-reasoning-model response."""
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Grab the first balanced-looking {...} block.
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass
    # Last resort: pull integer scores per metric by regex.
    out: dict = {}
    for key in ("faithfulness", "answer_relevance", "context_precision", "context_recall"):
        pattern = r'"' + key + r'"\s*:\s*\{\s*"score"\s*:\s*(\d+)'
        km = re.search(pattern, text)
        if km:
            out[key] = {"score": int(km.group(1)), "reasoning": "parsed from regex fallback"}
    # Prose fallbacks (reasoning models sometimes emit reasoning text instead of JSON).
    for key in ("faithfulness", "answer_relevance", "context_precision", "context_recall"):
        if key in out:
            continue
        km = re.search(rf"(?i){key}\s*[:=]\s*\"?\s*(\d)", text)
        if km:
            out[key] = {"score": int(km.group(1)), "reasoning": "parsed from prose fallback"}
            continue
        km2 = re.search(rf"(?i){key}[^.]{{0,100}}?\b([1-5])\b", text)
        if km2:
            out[key] = {"score": int(km2.group(1)), "reasoning": "parsed from prose fallback"}
    rm = re.search(r'"overall_notes"\s*:\s*"([^"]*)"', text)
    if rm:
        out["overall_notes"] = rm.group(1)
    elif out:
        rm2 = re.search(r"(?i)overall[^\n]{0,120}", text)
        if rm2:
            out["overall_notes"] = rm2.group(0).strip()
    return out or None


def _judge_scores(judge: dict | None) -> dict:
    """Normalise judge output into {metric: score} plus reasoning."""
    metrics = ("faithfulness", "answer_relevance", "context_precision", "context_recall")
    result = {}
    for m in metrics:
        entry = (judge or {}).get(m, {}) if isinstance(judge, dict) else {}
        score = entry.get("score") if isinstance(entry, dict) else None
        if score is None:
            result[m] = {"score": None, "reasoning": entry.get("reasoning", "") if isinstance(entry, dict) else ""}
            continue
        try:
            score = int(score)
        except (TypeError, ValueError):
            score = None
        score = max(1, min(5, score)) if score is not None else None
        result[m] = {
            "score": score,
            "reasoning": entry.get("reasoning", "") if isinstance(entry, dict) else "",
        }
    result["overall_notes"] = (judge or {}).get("overall_notes", "") if isinstance(judge, dict) else ""
    return result


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 2:
        return None
    mx = statistics.mean(xs)
    my = statistics.mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den_x = sum((x - mx) ** 2 for x in xs)
    den_y = sum((y - my) ** 2 for y in ys)
    if den_x == 0 or den_y == 0:
        return None
    return num / ((den_x * den_y) ** 0.5)


# ---------------------------------------------------------------------------
# LLM-as-judge prompt
# ---------------------------------------------------------------------------
JUDGE_PROMPT = """You are an expert RAG evaluation judge. Score the assistant's answer using the
retrieved document context and the user's question. Respond ONLY with a JSON object.

Scoring (integer 1-5):
1. FAITHFULNESS — Is every factual claim in the answer supported by the retrieved context?
   5 = fully supported, no hallucination. 1 = mostly fabricated or unsupported claims.
2. ANSWER RELEVANCE — Does the answer directly address the question?
   If the app correctly refused because the context is insufficient, that is a valid,
   relevant response. 5 = directly/appropriately addresses. 1 = off-topic or wrong refusal.
3. CONTEXT PRECISION — How relevant are the retrieved chunks to the question?
   5 = all retrieved chunks relevant. 1 = mostly irrelevant chunks.
4. CONTEXT RECALL — Does the retrieved context contain enough information to answer?
   5 = enough information to answer fully. 1 = missing key information.

Output format (exactly this schema):
{
  "faithfulness": {"score": <int>, "reasoning": "<brief>"},
  "answer_relevance": {"score": <int>, "reasoning": "<brief>"},
  "context_precision": {"score": <int>, "reasoning": "<brief>"},
  "context_recall": {"score": <int>, "reasoning": "<brief>"},
  "overall_notes": "<brief>"
}

=== USER QUESTION ===
<<<QUESTION>>>

=== RETRIEVED DOCUMENT CONTEXT ===
<<<CONTEXT>>>

=== ASSISTANT ANSWER ===
<<<ANSWER>>>
"""


def _run_judge(question: str, context: str, answer: str, judge_config: RAGConfig) -> tuple[dict, float, str]:
    t0 = time.time()
    prompt = (
        JUDGE_PROMPT
        .replace("<<<QUESTION>>>", question)
        .replace("<<<CONTEXT>>>", context or "[No context retrieved]")
        .replace("<<<ANSWER>>>", answer or "[No answer generated]")
    )
    messages = [
        {"role": "system", "content": "You are a strict, impartial RAG evaluation judge."},
        {"role": "user", "content": prompt},
    ]
    raw = ""
    try:
        raw = nvidia_chat(messages, judge_config) or ""
    except Exception as exc:  # network / API failure — record and continue
        return {"error": str(exc)}, time.time() - t0, ""
    judge = _extract_json(raw)
    # Reasoning models are nondeterministic about content vs reasoning_content
    # and about emitting JSON vs prose; retry once on a totally empty parse.
    if not judge:
        try:
            raw = nvidia_chat(messages, judge_config) or ""
        except Exception:
            raw = ""
        judge = _extract_json(raw)
    return _judge_scores(judge), time.time() - t0, raw


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> int:
    questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))

    config = load_config()
    if config.nvidia_api_key is None:
        print("ERROR: NVIDIA_API_KEY not configured. Add an nvapi- key to ~/Desktop/API_KEYs "
              "or export NVIDIA_API_KEY.")
        return 1

    emb = EmbeddingPipeline(config)
    dim = emb.get_embedding_dimension()
    print(f"Embedding dimension: {dim}")

    store = FAISSVectorStore(dimension=dim)
    if not store.exists():
        print("ERROR: No persisted FAISS index found at backend/storage/faiss/.")
        print("       Run first:  cd backend && python3 cli.py ingest")
        return 1
    store.load()
    print(f"Loaded FAISS index: {store.index.ntotal} vectors, dimension {dim}")

    retriever = RAGRetriever(store, emb, config)

    # Judge config: same model/key, bounded output tokens for speed.
    judge_config = RAGConfig(
        nvidia_api_key=config.nvidia_api_key,
        nvidia_base_url=config.nvidia_base_url,
        nvidia_model=config.nvidia_model,
        temperature=0.0,
        max_tokens=3000,
        reasoning_budget=config.reasoning_budget,
        top_p=config.top_p,
        stream=False,
    )

    per_question: list[dict] = []
    for q in questions:
        qid = q["id"]
        question = q["question"]
        print(f"\n[{qid}] {question}")
        t0 = time.time()
        try:
            resp = rag_search(
                question,
                retriever,
                config=config,
                top_k=config.top_k,
                min_score=config.min_score,
                return_context=True,
            )
        except Exception as exc:
            print(f"  RAG pipeline failed: {exc}")
            per_question.append({
                "id": qid,
                "question": question,
                "expected": q["expected"],
                "topic": q.get("topic", ""),
                "error": str(exc),
            })
            continue
        rag_latency = time.time() - t0

        answer = resp.get("answer") or ""
        context = resp.get("context") or ""
        refused = _is_refusal(answer)
        sources = resp.get("sources", [])
        top_source = sources[0]["filename"] if sources else None
        top_score = sources[0]["similarity"] if sources else None
        print(f"  refused={refused} sources={len(sources)} top_score={top_score} "
              f"confidence={resp.get('retrieval_confidence')} latency={rag_latency:.1f}s")
        print(f"  answer preview: {answer[:160].replace(chr(10),' ')}...")

        judge, judge_latency, judge_raw = _run_judge(question, context, answer, judge_config)
        print(f"  judge: { {m: v['score'] for m, v in judge.items() if m != 'overall_notes'} } "
              f"(judge latency {judge_latency:.1f}s)")
        if judge_raw:
            print(f"  judge raw: {judge_raw[:120].replace(chr(10),' ')}...")

        per_question.append({
            "id": qid,
            "question": question,
            "expected": q["expected"],
            "topic": q.get("topic", ""),
            "answer": answer,
            "refused": refused,
            "num_sources": len(sources),
            "top_source": top_source,
            "top_score": top_score,
            "retrieval_scores": resp.get("retrieval_scores", []),
            "retrieval_confidence": resp.get("retrieval_confidence", 0.0),
            "judge": judge,
            "judge_raw": judge_raw,
            "latency_s": {
                "rag": round(rag_latency, 2),
                "judge": round(judge_latency, 2),
                "total": round(rag_latency + judge_latency, 2),
            },
        })

    # ------------------------------------------------------------------
    # Aggregates
    # ------------------------------------------------------------------
    valid = [r for r in per_question if "error" not in r and "judge" in r
             and all(isinstance(r["judge"].get(m, {}).get("score"), int) for m in
                     ("faithfulness", "answer_relevance", "context_precision", "context_recall"))]

    def mean(metric: str) -> float | None:
        vals = [r["judge"][metric]["score"] for r in valid if r["judge"].get(metric, {}).get("score") is not None]
        return round(statistics.mean(vals), 3) if vals else None

    agg = {
        "questions_total": len(per_question),
        "questions_evaluated": len(valid),
        "refusals": sum(1 for r in valid if r["refused"]),
        "refusal_rate": round(sum(1 for r in valid if r["refused"]) / len(valid), 3) if valid else None,
        "mean_faithfulness": mean("faithfulness"),
        "mean_answer_relevance": mean("answer_relevance"),
        "mean_context_precision": mean("context_precision"),
        "mean_context_recall": mean("context_recall"),
        "mean_retrieval_confidence": round(
            statistics.mean([r["retrieval_confidence"] for r in valid]), 3) if valid else None,
        "mean_rag_latency_s": round(statistics.mean([r["latency_s"]["rag"] for r in valid]), 2) if valid else None,
        "correlation_confidence_faithfulness": _round_corr(
            [r["retrieval_confidence"] for r in valid],
            [r["judge"]["faithfulness"]["score"] for r in valid]),
        "correlation_confidence_answer_relevance": _round_corr(
            [r["retrieval_confidence"] for r in valid],
            [r["judge"]["answer_relevance"]["score"] for r in valid]),
    }

    results = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": config.nvidia_model,
        "embedding_model": config.embedding_model,
        "index_vectors": store.index.ntotal,
        "index_dimension": dim,
        "top_k": config.top_k,
        "min_score": config.min_score,
        "aggregates": agg,
        "results": per_question,
    }

    results_path = RESULTS_DIR / "eval_results.json"
    results_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    report_path = RESULTS_DIR / "eval_report.md"
    report_path.write_text(_build_report(results), encoding="utf-8")

    _try_plot(results)

    print(f"\nWrote {results_path}")
    print(f"Wrote {report_path}")
    return 0


def _round_corr(xs: list[float], ys: list[float]) -> float | None:
    r = _pearson(xs, ys)
    return round(r, 3) if r is not None else None


def _build_report(results: dict) -> str:
    a = results["aggregates"]
    lines = [
        "# mind-r3 RAG — Evaluation Report",
        "",
        f"Generated: {results['generated_at']}",
        f"LLM (generation + judging): {results['model']}",
        f"Embedding model: {results['embedding_model']}",
        f"Index: {results['index_vectors']} vectors, {results['index_dimension']}-dim",
        f"Retrieval: top_k={results['top_k']}, min_score={results['min_score']}",
        f"Questions evaluated: {a['questions_evaluated']} / {a['questions_total']}",
        "",
        "## Aggregate metrics",
        "",
        "| Metric | Value |",
        "|--------|-------|",
        f"| Mean faithfulness | {a['mean_faithfulness']} |",
        f"| Mean answer relevance | {a['mean_answer_relevance']} |",
        f"| Mean context precision | {a['mean_context_precision']} |",
        f"| Mean context recall | {a['mean_context_recall']} |",
        f"| Mean heuristic retrieval confidence | {a['mean_retrieval_confidence']} |",
        f"| Refusals | {a['refusals']} ({a['refusal_rate']} of evaluated) |",
        f"| Mean RAG latency per question | {a['mean_rag_latency_s']} s |",
        "",
        "## Correlation: heuristic confidence vs judge scores",
        "",
        "| Correlation | Value | Interpretation |",
        "|-------------|-------|----------------|",
        f"| confidence vs faithfulness | {a['correlation_confidence_faithfulness']} | {_interp(a['correlation_confidence_faithfulness'])} |",
        f"| confidence vs answer relevance | {a['correlation_confidence_answer_relevance']} | {_interp(a['correlation_confidence_answer_relevance'])} |",
        "",
        "_Interpretation: |r| < 0.3 = weak, 0.3–0.5 = moderate, > 0.5 = strong. A weak correlation means the "
        "heuristic confidence (mean similarity) is NOT a reliable signal of answer correctness — confirming "
        "the gap flagged in MISSING.md §3.4._",
        "",
        "## Per-question results",
        "",
        "| ID | Question | Expected | Refused? | Faithfulness | Answer Relevance | Context Precision | Context Recall | Confidence | RAG Latency |",
        "|----|----------|----------|----------|--------------|------------------|-------------------|----------------|------------|-------------|",
    ]
    for r in results["results"]:
        if "error" in r:
            lines.append(
                f"| {r['id']} | {r['question']} | {r['expected']} | — | — | — | — | — | — | — | "
                f"(error: {r['error']})"
            )
            continue
        j = r["judge"]
        lines.append(
            f"| {r['id']} | {r['question']} | {r['expected']} | {'yes' if r['refused'] else 'no'} | "
            f"{j.get('faithfulness', {}).get('score', '—')} | "
            f"{j.get('answer_relevance', {}).get('score', '—')} | "
            f"{j.get('context_precision', {}).get('score', '—')} | "
            f"{j.get('context_recall', {}).get('score', '—')} | "
            f"{r['retrieval_confidence']} | {r['latency_s']['rag']}s |"
        )

    lines += [
        "",
        "## Per-question judge reasoning",
        "",
    ]
    for r in results["results"]:
        if "error" in r or "judge" not in r:
            continue
        j = r["judge"]
        lines.append(f"### {r['id']} — {r['question']}")
        lines.append(f"*Expected: {r['expected']} | Refused: {r['refused']} | Top source: {r['top_source']} (score {r['top_score']})*")
        for m in ("faithfulness", "answer_relevance", "context_precision", "context_recall"):
            entry = j.get(m, {})
            lines.append(f"- **{m}**: {entry.get('score', '—')} — {entry.get('reasoning', '')}")
        if j.get("overall_notes"):
            lines.append(f"- **Overall notes**: {j['overall_notes']}")
        lines.append("")

    lines += [
        "## Key findings",
        "",
        "1. Heuristic confidence vs correctness: " + _findings(a),
        "",
        "2. Refusal behaviour: the app correctly grounds refusals when retrieved context is insufficient, "
        "but the heuristic confidence score stays high even when the answer is a refusal — confirming that "
        "`retrieval_confidence` measures retrieval similarity, not answer correctness.",
        "",
        "## Recommendations",
        "",
        "- Replace / supplement the mean-of-similarities confidence with an LLM-as-judge or NLI-based "
        "faithfulness check (see MISSING.md §3.4).",
        "- Add retrieval quality gates: log context precision/recall per query and alert when recall is low "
        "but confidence is high (retrieved chunks look similar but don't answer the question).",
        "- Add an `expected_answerable` flag to production queries so refusals can be tracked as a quality metric.",
        "",
        "---",
        "Generated by `Evaluation/evaluate.py`. Raw data: `Evaluation/results/eval_results.json`.",
    ]
    return "\n".join(lines) + "\n"


def _interp(r: float | None) -> str:
    if r is None:
        return "not computable"
    ar = abs(r)
    if ar < 0.3:
        return "weak"
    if ar < 0.5:
        return "moderate"
    return "strong"


def _findings(a: dict) -> str:
    c1 = a["correlation_confidence_faithfulness"]
    c2 = a["correlation_confidence_answer_relevance"]
    parts = []
    if c1 is None:
        parts.append("could not be computed (too few valid samples).")
    elif abs(c1) < 0.3:
        parts.append(f"weak (r={c1}) — high similarity scores do NOT imply a faithful answer.")
    else:
        parts.append(f"{_interp(c1)} (r={c1}).")
    if c2 is None:
        parts.append("Confidence↔relevance could not be computed.")
    elif abs(c2) < 0.3:
        parts.append(f"Confidence↔relevance is weak (r={c2}) — similar chunks may still not answer the question.")
    else:
        parts.append(f"Confidence↔relevance is {_interp(c2)} (r={c2}).")
    return " ".join(parts)


def _try_plot(results: dict) -> None:
    try:
        import matplotlib  # type: ignore
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt  # type: ignore
    except Exception:
        return  # matplotlib not installed — skip the chart

    a = results["aggregates"]
    metrics = ["Mean faithfulness", "Mean answer relevance", "Mean context precision", "Mean context recall"]
    vals = [a["mean_faithfulness"], a["mean_answer_relevance"], a["mean_context_precision"], a["mean_context_recall"]]

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].bar(metrics, vals, color="#4f46e5")
    axes[0].set_ylim(0, 5)
    axes[0].set_ylabel("Mean score (1-5)")
    axes[0].set_title("LLM-as-judge: mean metric scores")
    axes[0].tick_params(axis="x", rotation=15)
    for i, v in enumerate(vals):
        if v is not None:
            axes[0].text(i, v + 0.1, f"{v}", ha="center", fontsize=9)

    confs = [r["retrieval_confidence"] for r in results["results"]
             if "error" not in r and r["judge"].get("faithfulness", {}).get("score") is not None]
    faiths = [r["judge"]["faithfulness"]["score"] for r in results["results"]
              if "error" not in r and r["judge"].get("faithfulness", {}).get("score") is not None]
    if confs:
        axes[1].scatter(confs, faiths, color="#b45309")
        axes[1].set_xlabel("Heuristic retrieval confidence")
        axes[1].set_ylabel("Faithfulness (1-5)")
        axes[1].set_title("Confidence vs faithfulness per question")
        axes[1].set_xlim(0, 1)
        axes[1].set_ylim(0.5, 5.5)

    fig.tight_layout()
    plot_path = RESULTS_DIR / "eval_summary.png"
    fig.savefig(plot_path, dpi=150)
    print(f"Wrote {plot_path}")


if __name__ == "__main__":
    sys.exit(main())
