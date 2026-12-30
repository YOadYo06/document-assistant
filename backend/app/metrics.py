from prometheus_client import Counter, Histogram

BUCKETS = (0.25, 0.5, 1, 2, 3, 5, 8, 10, 15, 30, 60, 120)  # includes the 3 s and 10 s targets

FIRST_TOKEN = Histogram("answer_first_token_seconds", "Question received to first token", buckets=BUCKETS)
FULL_ANSWER = Histogram("answer_full_seconds", "Question received to end of answer", buckets=BUCKETS)
INGESTION = Histogram("ingestion_seconds", "Time to process one document", buckets=BUCKETS)
LLM_ERRORS = Counter("llm_errors_total", "Answers that fell back to passages")
FAILED_DOCUMENTS = Counter("documents_failed_total", "Documents marked FAILED")