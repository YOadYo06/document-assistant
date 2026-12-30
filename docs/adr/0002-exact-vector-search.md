# ADR 0002: exact vector search, no HNSW yet

**Status:** accepted

**Decision:** Filter by owner, then compare every remaining vector.

**Alternatives:** An HNSW index.

**Reason:** Exact results. An approximate index filtered by owner can return too few rows. A user has few chunks.

**Cost we accept:** Gets slower as one user's documents grow. Revisit around 100k chunks per user, with pgvector iterative scans.