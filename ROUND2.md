    --strategy flag: per-strategy assessment
    
    1. Deterministic token matching (current)
    What it improves: Baseline; already implemented in answer_procedure() (src/zabm/procedures.py:1422).
    Difficulty: None — it is the existing implementation.
    Pros: Fail-closed, verifiable page citations, fully explainable, ADR 0004 compliant, deterministic.
    Cons: Recall bounded by ingestion quality; no tolerance for paraphrasing or synonyms.
    Pitfalls: If ingestion mis-parses headings, aliases, or step boundaries, the procedure is unreachable regardless of matching logic quality.
    
    
    
    2. Vector / semantic search
    What it improves: Higher recall; handles paraphrasing (e.g. "bleed brake" vs "remove air from system") that exact token matching misses.
    Difficulty: Medium–Hard. Requires porting evaluation-time retrieval (_vector_retrieve in src/zabm/evaluation.py) into answer_procedure, wiring an embedding provider, and mapping vector hits back to exact procedure steps with physical page citations.
    Pros: Semantic recall beyond literal token overlap.
    Cons: Black-box relevance scoring; non-deterministic across runs; weak citation traceability to exact page spans.
    Pitfalls: Alone, it risks returning relevant-sounding but incorrect procedure steps without verifiable evidence grounding.
    
    
    
    3. Hybrid (BM25 + vectors + RRF)
    What it improves: Best balance of recall and precision; combines keyword precision with semantic recall, fused via reciprocal rank fusion.
    Difficulty: Hard. Requires both BM25 and vector infrastructure, RRF combination logic, then a deterministic verification gate on candidate output.
    Pros: Strongest candidate retrieval coverage among search-based approaches.
    Cons: Most complex to implement and maintain; still requires downstream verification to be safe.
    Pitfalls: Without a hard verification gate, hybrid ranking can surface a wrong procedure above the correct one.
    
    
    
    4. LLM-only generation
    What it improves: No dependency on ingestion catalog quality; handles novel phrasing and user queries that don't match any indexed heading.
    Difficulty: Easy to prototype; hard to make safe and verifiable.
    Pros: Flexible natural language output; not limited by what was extracted during ingestion.
    Cons: Hallucination risk on safety-critical procedures (brake bleeding, torque values, hose replacement); weak or absent verifiable citations; non-deterministic output.
    Pitfalls: Even with post-generation catalog citation checks, citation existence does not guarantee step text matches source content, and missing steps/warnings are invisible to citation checks.
    
    
    
    5. Graph / knowledge base
    What it improves: Structured entity resolution for specifications and compatibility questions (components, models, manufacturers, relations).
    Difficulty: Very hard. Nothing exists in the codebase; requires entity extraction, relation modeling, and a graph store.
    Pros: Good for spec/compatibility lookups where relationships matter more than procedure text.
    Cons: Overkill for procedure retrieval; high upfront build cost; still needs source evidence per claim to satisfy citation requirements.
    Pitfalls: Does not directly address procedure step retrieval; building and maintaining the graph is a separate
    large project.
