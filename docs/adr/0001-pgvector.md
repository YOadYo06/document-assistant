# ADR 0001: pgvector

**Status:** accepted

**Decision:** Store vectors in PostgreSQL.

**Alternatives:** Qdrant, Pinecone.

**Reason:** One database; owner filter and deletes are ordinary SQL in one transaction.

**Cost we accept:** Less specialised than a vector database at very large scale.