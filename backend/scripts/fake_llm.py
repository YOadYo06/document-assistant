"""A stand-in LLM server speaking the OpenAI streaming format. It quotes the first source.
Use it in tests, or to develop without a real model:  python scripts/fake_llm.py"""
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def answer_for(prompt: str) -> str:
    source = re.search(r"<source id=\"1\"[^>]*>\n(.*?)\n</source>", prompt, re.S)
    return f"{source.group(1)[:200]} [1]" if source else "I could not find this in your documents."


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        reply = answer_for(body["messages"][-1]["content"])
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for piece in re.findall(r"\S+\s*", reply):
            event = {"choices": [{"delta": {"content": piece}}]}
            self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print("fake LLM on http://localhost:11500/v1")
    ThreadingHTTPServer(("0.0.0.0", 11500), Handler).serve_forever()