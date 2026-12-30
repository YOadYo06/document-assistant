# Multilingual Document Assistant

Upload PDFs in French, English or Arabic, ask questions, get streamed answers that cite document and page.

FastAPI · PostgreSQL + pgvector · Redis · Kafka · S3 · Angular · Docker Compose

```bash
docker compose --profile app up -d --build   # http://localhost:8080
```

For development see [ARCHITECTURE.md](ARCHITECTURE.md). The default `MODELS=fake` is for wiring and tests only:
it matches words, not meaning. Use `MODELS=hf` for real answers.