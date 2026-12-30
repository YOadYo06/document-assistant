CREATE TABLE conversations (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    uuid        NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX conversations_user_idx ON conversations (user_id, created_at DESC);

CREATE TABLE messages (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- ascending = chat order
    conversation_id uuid        NOT NULL REFERENCES conversations (id) ON DELETE CASCADE,
    role            text        NOT NULL CHECK (role IN ('user', 'assistant')),
    content         text        NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX messages_conversation_idx ON messages (conversation_id, id);

CREATE TABLE citations (
    message_id bigint NOT NULL REFERENCES messages (id) ON DELETE CASCADE,
    number     int    NOT NULL,  -- the [1] in the text
    chunk_id   bigint NOT NULL REFERENCES chunks (id) ON DELETE CASCADE,
    PRIMARY KEY (message_id, number)
);

CREATE TABLE feedback (
    message_id bigint NOT NULL REFERENCES messages (id) ON DELETE CASCADE,
    user_id    uuid   NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    rating     int    NOT NULL CHECK (rating IN (-1, 1)),
    PRIMARY KEY (message_id, user_id)
);