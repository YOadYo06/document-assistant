from tests.test_chat import ask


def test_metrics_are_exposed(client, new_user):
    ask(client, new_user(), "anything?")
    body = client.get("/metrics/").text
    assert "answer_full_seconds_count" in body