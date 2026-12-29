CREATE TABLE documents (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id   uuid        NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    filename   text        NOT NULL,
    s3_key     text        NOT NULL,
    sha256     text        NOT NULL,
    lang       text,
    status     text        NOT NULL DEFAULT 'UPLOADED'
               CHECK (status IN ('UPLOADED', 'PROCESSING', 'READY', 'FAILED')),
    error      text,
    attempts   int         NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (owner_id, sha256)          -- the same user cannot upload the same file twice
);
CREATE INDEX documents_owner_idx ON documents (owner_id, created_at DESC, id DESC);