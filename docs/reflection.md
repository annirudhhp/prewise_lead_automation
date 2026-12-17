# Reflection

## Limitations
- Uses deterministic rules and regex/schema validation rather than a live LLM API call, so nuanced Hinglish or multi-turn intent can be limited.
- Follow-ups and meeting bookings are simulated in SQLite rather than sent via live email, WhatsApp, or calendar APIs.

## Cost & Latency
- Local evaluation averages ~0.14–0.28 ms per lead at $0.00 cost. Adding a lightweight LLM API would add network latency and minor per-lead token cost.

## What I Would Do Next
- Connect an optional LLM provider behind an environment variable for deeper semantic extraction and multilingual handling.
- Add a simple dashboard and human-outcome feedback loop to refine scoring thresholds over time.