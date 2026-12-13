"""Serve the frontend and the sem7 mentor from the same local origin."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from pathlib import Path
from urllib.parse import urlsplit

from lti import COOKIE, LAUNCH_PATH, SESSION_SECONDS, LtiTool


ROOT = Path(__file__).resolve().parent
API_PATH = "/api/mentor"
MAX_QUESTION_LENGTH = 2000


def answer_payload(answer):
    if answer.refused or not answer.citations or answer.invalid_citation_numbers:
        return {"text": "В материалах курса этого нет.", "sources": [], "refused": True}
    chunks = {item.chunk.chunk_id: item.chunk for item in answer.retrieved}
    sources = []
    for citation in answer.citations:
        chunk = chunks[citation.chunk_id]
        pages = str(citation.page_from)
        if citation.page_from != citation.page_to:
            pages += f"–{citation.page_to}"
        sources.append({
            "number": citation.n,
            "docId": citation.doc_id,
            "document": citation.doc_title,
            "section": citation.section,
            "pages": f"стр. {pages}",
            "excerpt": chunk.text,
        })
    return {"text": answer.answer_text, "sources": sources, "refused": False}


def contextual_question(question, history):
    if not isinstance(question, str) or not 0 < len(question.strip()) <= MAX_QUESTION_LENGTH:
        raise ValueError
    if not isinstance(history, list) or len(history) > 2 or any(
        not isinstance(item, str) or not 0 < len(item.strip()) <= MAX_QUESTION_LENGTH
        for item in history
    ):
        raise ValueError
    question = question.strip()
    if not history:
        return question
    previous = "\n".join(f"- {item.strip()[:500]}" for item in history)
    return f"Предыдущие вопросы для контекста:\n{previous}\n\nТекущий вопрос: {question}"


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, mentor_service, **kwargs):
        self.mentor_service = mentor_service
        super().__init__(*args, directory=str(ROOT / "dist"), **kwargs)

    def send_body(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        if urlsplit(self.path).path == "/mentor-config.js":
            self.send_body(200, "text/javascript; charset=utf-8",
                           f"export const mentorEndpoint = {json.dumps(API_PATH)};".encode())
            return
        super().do_GET()

    def do_HEAD(self):
        if urlsplit(self.path).path == "/mentor-config.js":
            self.do_GET()
            return
        super().do_HEAD()

    def do_POST(self):
        if self.path == LAUNCH_PATH and self.server.lti:
            self.launch_from_moodle()
            return
        if self.path != API_PATH:
            self.send_error(404)
            return
        if self.headers.get("Origin", f"http://{self.headers.get('Host')}") != self.server.origin:
            self.send_error(403)
            return
        if self.server.lti and not self.server.lti.has_session(self.headers.get("Cookie", "")):
            self.send_error(401, "Launch the mentor from Moodle")
            return
        if self.headers.get_content_type() != "application/json":
            self.send_error(415)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 65536:
                raise ValueError
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError
            question = contextual_question(data.get("question"), data.get("history", []))
        except ValueError:
            self.send_error(400, "Invalid question")
            return
        try:
            payload = answer_payload(self.mentor_service.ask(question))
        except Exception:
            logging.exception("Mentor request failed")
            self.send_error(502, "Mentor unavailable")
            return
        self.send_body(200, "application/json; charset=utf-8",
                       json.dumps(payload, ensure_ascii=False).encode())

    def launch_from_moodle(self):
        if self.headers.get_content_type() != "application/x-www-form-urlencoded":
            self.send_error(415)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 65536:
                raise ValueError
            token = self.server.lti.launch(self.rfile.read(length))
        except ValueError:
            self.send_error(403, "Invalid Moodle launch")
            return
        self.send_response(303)
        self.send_header("Location", "/#mentor")
        self.send_header("Set-Cookie", f"{COOKIE}={token}; Path={API_PATH}; Max-Age={SESSION_SECONDS}; Secure; HttpOnly; SameSite=Lax")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "backend" / "config.yaml")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        lti = LtiTool.from_env()
    except ValueError as error:
        parser.error(str(error))

    from mentor.__main__ import make_answer_service
    from mentor.config import load_settings

    service = make_answer_service(load_settings(args.config))
    with ThreadingHTTPServer(("127.0.0.1", args.port), partial(Handler, mentor_service=service)) as server:
        server.lti = lti
        local_origin = f"http://127.0.0.1:{server.server_port}"
        server.origin = lti.origin if lti else local_origin
        print(local_origin, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
