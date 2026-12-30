-- Events waiting to be sent to Kafka, written in the SAME transaction as the data they describe
CREATE TABLE outbox (
    id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    topic   text  NOT NULL,
    msg_key text  NOT NULL,
    payload jsonb NOT NULL
);