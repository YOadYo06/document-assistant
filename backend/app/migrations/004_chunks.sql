CREATE TABLE chunks (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id uuid         NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    page        int          NOT NULL,
    position    int          NOT NULL,
    text        text         NOT NULL,
    ts_config   regconfig    NOT NULL,   -- 'french', 'english' or 'arabic'
    tsv         tsvector     NOT NULL,   -- for keyword search
    embedding   vector(1024) NOT NULL,
    UNIQUE (document_id, position)
);
CREATE INDEX chunks_tsv_idx ON chunks USING gin (tsv);
-- No vector index on purpose: see docs/adr/0002-exact-vector-search.md