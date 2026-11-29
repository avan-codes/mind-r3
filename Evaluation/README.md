# mind-r3 RAG — Evaluation

This folder contains the answer/retrieval evaluation harness for the mind-r3
RAG application (`backend/`). It addresses the gap listed in
`MISSING.md` §3.4: *"No answer evaluation / confidence beyond heuristic"*
— `retrieval_confidence` is a mean-of-similarities heuristic, not a measure
of answer correctness.

## What it evaluates

Using an **LLM-as-judge** (the same NVIDIA Nemotron model the app uses), each
test question is run through the real RAG pipeline (retrieval from the
persisted FAISS index + answer generation), then the judge scores four
RAGAS-style metrics on a 1-5 scale:

| Metric | What it measures |
|--------|------------------|
| **Faithfulness** | Is every claim in the answer supported by the retrieved context? (no hallucination) |
| **Answer Relevance** | Does the answer directly address the user's question? |
| **Context Precision** | Are the retrieved chunks relevant to the question? |
| **Context Recall** | Does the retrieved context contain enough information to answer? |

It also records the app's **heuristic retrieval confidence** (mean of
similarities) and per-query latency, then correlates heuristic confidence
against the judge's correctness scores — exposing whether the heuristic is a
reliable signal (it usually isn't; see `results/eval_report.md`).

## Files

- `eval_questions.json` — test questions, each tagged `answerable` /
  `unanswerable` / `out_of_domain` (refusal-behaviour tests).
- `evaluate.py` — runs the pipeline + LLM-as-judge, writes JSON + Markdown
  results to `results/`.
- `results/` — generated at run time: `eval_results.json` (raw per-question
  data) and `eval_report.md` (human-readable report).

## Prerequisites

Run from the project root:

```bash
cd /home/pranjal/Desktop/Heaven/Freelancing/resumes_building/projects/mind-r3
```

The backend dependencies must be installed (see `README.md` Installation):

```bash
cd backend && pip install --break-system-packages -r requirements.txt
```

The NVIDIA API key must be discoverable (read automatically by
`backend/src/config.py`):

- `~/Desktop/API_KEYs` containing a line starting with `nvapi-`, or
- `export NVIDIA_API_KEY=nvapi-...`

The persisted FAISS index must exist (`backend/storage/faiss/`). Build it
first if missing:

```bash
cd backend && python3 cli.py ingest
```

## Running

```bash
python3 Evaluation/evaluate.py
```

This calls the NVIDIA API once per question for answer generation and once per
question for judging (9 questions ≈ 18 API calls, a few minutes). Results land
in `Evaluation/results/`:

```bash
cat Evaluation/results/eval_report.md
```

## Outputs

- `results/eval_results.json` — per-question: question, expected class,
  app answer, whether the app refused, judge scores (1-5 each) + reasoning,
  retrieval scores, heuristic confidence, latencies; plus aggregate means and
  confidence↔judge-score correlations.
- `results/eval_report.md` — summary table, aggregate metrics, correlation
  findings, and recommendations.
