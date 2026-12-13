import hashlib
import json
import re
import threading
import time
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parent
LECTURES = ROOT / "course.txt"
THRESHOLD = 0.88
TTL = 1800
# Sections selected before evaluation, one-based lines in the supplied lecture transcript.
PASSAGES = [(6, 402, 406), (6, 430, 434), (7, 495, 495), (7, 497, 499),
            (7, 501, 505), (7, 507, 511)]
MODEL = "qwen2.5:1.5b"


def rewrite(question, history):
    if not history:
        return question
    # Carry the last explicit topic through at most three preceding user turns.
    topic = next((q for q in reversed(history[-3:]) if not re.match(
        r"^(а |зачем именно|почему именно|и для )", q, re.I)), "")
    if not topic:
        return question
    if re.search(r"вес|заним|размер модели", topic, re.I):
        size = re.search(r"\d+\s*[bв]\b", topic, re.I)
        fmt = re.search(r"\b(?:Q4|FP16|FP32|INT8)\b", topic, re.I)
        if size and fmt and re.fullmatch(r"А (?:для |в )?(?:\d+\s*[bв]|Q4|FP16|FP32|INT8)[?.! ]*", question, re.I):
            combined = " ".join(history[-3:] + [question])
            sizes = re.findall(r"\d+\s*[bв]\b", combined, re.I)
            formats = re.findall(r"\b(?:Q4|FP16|FP32|INT8)\b", combined, re.I)
            return f"Сколько ГБ занимают веса модели {sizes[-1]} в формате {formats[-1]}?"
    if re.search("чанк|перекрыти", topic, re.I):
        if re.fullmatch(r"А (какое )?перекрытие[?.! ]*", question, re.I):
            return "Какое перекрытие в токенах используют между чанками при индексации RAG?"
        if re.fullmatch(r"(А )?(зачем|почему)( оно| это)?[?.! ]*", question, re.I):
            if any("перекрыти" in q.lower() for q in history[-3:]):
                return "Зачем нужно перекрытие соседних чанков при индексации RAG?"
    if re.search("KV.кэш", topic, re.I) and re.match(r"^А ", question, re.I):
        return "Вопрос о KV-кэше языковой модели: " + question
    return question


def qualifiers(text):
    return sorted(re.findall(r"\d+(?:[.,]\d+)?|\b(?:fp|int|q)(?=\d)|\bне\b", text.lower()))


class Tutor:
    def __init__(self):
        self.http = httpx.Client(base_url="http://127.0.0.1:11435/api/", trust_env=False, timeout=360)
        self.lock = threading.Lock()
        self.version = None
        self.cache = []

    def embed(self, texts):
        response = self.http.post("embed", json={"model": "bge-m3", "input": texts, "keep_alive": "45m"})
        response.raise_for_status()
        vectors = np.array(response.json()["embeddings"])
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

    def refresh(self):
        raw = LECTURES.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest == self.version:
            return
        lines = raw.decode("utf-8-sig").splitlines()
        passages = [(chapter, start, end, " ".join(lines[start-1:end]).strip())
                    for chapter, start, end in PASSAGES]
        vectors = self.embed([p[3] for p in passages])
        self.passages, self.vectors, self.version = passages, vectors, digest
        self.cache.clear()

    def ask(self, question, history, mode):
        started = time.perf_counter()
        with self.lock:
            self.refresh()
            query = rewrite(question, history) if mode in ("memory", "both") else question
            vector = self.embed([query])[0]
            incomplete = bool(re.match(r"^(а |зачем именно|почему именно|и для )", query, re.I))
            enabled = mode in ("cache", "both") and not incomplete
            now = time.monotonic()
            self.cache = [entry for entry in self.cache if entry[0] > now]
            best = None
            score = -1
            if enabled:
                for _, key, candidate, result in self.cache:
                    similarity = float(vector @ candidate)
                    if similarity > score and qualifiers(key) == qualifiers(query):
                        best, score = (key, result), similarity
            hit = best is not None and score >= THRESHOLD
            if incomplete and mode in ("memory", "both"):
                result = {"answer": "Нет данных. Уточните тему вопроса.", "sources": []}
            elif hit:
                key, result = best
            else:
                result = self.generate(query, vector)
                if enabled and result["answer"] and "нет данных" not in result["answer"].lower():
                    self.cache.append((time.monotonic() + TTL, query, vector, result))
                    self.cache = self.cache[-128:]
            return dict(result, query=query, hit=hit, matched=key if hit else None,
                        similarity=round(score, 4) if best else None,
                        ms=round((time.perf_counter()-started)*1000, 1))

    def generate(self, query, vector):
        ids = np.argsort(-(self.vectors @ vector))[:2]
        sources = [self.passages[i] for i in ids]
        context = "\n".join(f"[{i}] {s[3]}" for i, s in enumerate(sources, 1))
        prompt = ("Ответь по фрагментам лекций одним коротким предложением на русском. "
                  "Если вопрос неполный или сведений нет, напиши «Нет данных». "
                  "Для размера весов в ГБ умножай число миллиардов параметров на коэффициент формата из лекции. "
                  "Сохраняй единицы и числа.\n" + context + "\nВопрос: " + query)
        response = self.http.post("chat", json={"model": MODEL, "stream": False, "keep_alive":"45m",
            "messages": [{"role":"user","content":prompt}],
            "options":{"temperature":0, "seed":42, "num_ctx":2048, "num_predict":80}})
        response.raise_for_status()
        return {"answer":response.json()["message"]["content"].strip(), "sources":sources}


def materials():
    from html import escape
    lines = LECTURES.read_text(encoding="utf-8-sig").splitlines()
    heads = [i for i, line in enumerate(lines, 1) if line.startswith("ГЛАВА ")]
    names = ["Вес модели", "Запас VRAM и KV-кэш", "Размер и перекрытие чанков",
             "Векторный индекс", "Поиск фрагментов", "Генерация с контекстом"]
    lessons = []
    for n, (head, limit) in enumerate(zip(heads, heads[1:] + [len(lines)+1]), 1):
        title = escape(lines[head-1].split(" · ")[-1])
        cuts = {head+1: "Введение", limit: ""}
        for (chapter, a, b), name in zip(PASSAGES, names):
            if chapter == n:
                cuts[a] = name
                cuts[b+1] = "Продолжение лекции"
        sections = []
        points = sorted(cuts)
        for a,b in zip(points, points[1:]):
            paragraphs = [escape(t) for t in lines[a-1:b-1] if t.strip()]
            if paragraphs:
                sections.append(dict(id=f"line-{a}", title=cuts[a], text=paragraphs))
        lessons.append(dict(id=f"lecture-{n}", title=title, sections=sections,
            minutes=max(1, round(len(" ".join(lines[head:limit-1]).split())/180)),
            intro=f"Лекция {n} курса о языковых моделях",
            note="Наставник ищет по выбранным фрагментам лекций 6 и 7."))
    return [dict(title="Материалы", lessons=lessons)]


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT.parent / "dist"), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/mentor-config.js":
            content, mime = 'export const mentorEndpoint = "/ask";', "text/javascript"
        elif path == "/materials":
            content, mime = json.dumps(materials(), ensure_ascii=False), "application/json"
        else:
            return super().do_GET()
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.end_headers()
        self.wfile.write(content.encode())

    def do_POST(self):
        if self.path != "/ask" or self.headers.get_content_type() != "application/json":
            return self.send_error(400)
        try:
            size = int(self.headers.get("Content-Length",0))
            if not 0 < size <= 50000:
                raise ValueError
            data = json.loads(self.rfile.read(size))
            q, history, mode = data["question"], data["history"], data["mode"]
            if not isinstance(q,str) or not 0 < len(q.strip()) <= 1000 or mode not in ("base","cache","memory","both"):
                raise ValueError
            if not isinstance(history,list) or len(history)>3 or any(not isinstance(x,str) or len(x)>1000 for x in history):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return self.send_error(400)
        try:
            result = self.server.tutor.ask(q.strip(),history,mode)
        except (httpx.HTTPError, OSError, ValueError):
            return self.send_error(502)
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.end_headers()
        self.wfile.write(json.dumps(result,ensure_ascii=False).encode())


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1",8788),Handler)
    server.tutor = Tutor()
    server.serve_forever()
