#!/usr/bin/env python3
"""OpenAI-compatible server for Inkling 2 Mini, for Fireworks grading.

vLLM is not installed on the grading machine, so this serves the model with
Hugging Face transformers (native Inkling2Loop support) and the standard
library HTTP server. It speaks the subset of the OpenAI API that the
extension and grade_student_pvalue_answers_gemma.py use:

  GET  /v1/models
  GET  /health
  POST /v1/chat/completions   (non-streaming)
  POST /v1/completions        (prompt is sent as one user message)

Thinking: Inkling writes a hidden thinking block before every answer, even at
effort 0. The extension caps replies at 120 tokens, so by default the server
starts the model directly in the answer block (no thinking). Send
"reasoning_effort": "low" | "medium" | "high" (or a number in (0, 0.99]) to
let it think; the thinking then comes back in message.reasoning_content.

Run on the GPU machine (bf16, ~53 GB of GPU memory, ~50 s to load):

  env -u LD_LIBRARY_PATH HF_HOME=/mnt/drive_b/hf_cache HF_HUB_OFFLINE=1 \
    /mnt/drive_b/loop/gpuenv/bin/python inkling_server.py --port 8000

It listens on 127.0.0.1 only. Reach it from another computer with an SSH
tunnel (ssh -N -L 8000:127.0.0.1:8000 <user>@<this machine>), then use
http://127.0.0.1:8000/v1/chat/completions on that computer.
"""
import argparse
import ipaddress
import json
import re
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import torch
import transformers
from transformers import AutoTokenizer

MODEL_ID = "thinkingmachines/Inkling-2-Mini"
EFFORT_NAMES = {"none": 0.0, "minimal": 0.1, "low": 0.2, "medium": 0.7,
                "high": 0.9, "xhigh": 0.99, "max": 0.99}
END_SAMPLING_ID = 200006  # <|content_model_end_sampling|>
NO_THINK_PREFILL = "<|message_model|><|content_text|>"
SEGMENT_RE = re.compile(r"<\|message_model\|>")
SPECIAL_RE = re.compile(r"<\|[a-z_0-9]+\|>")
EXTENSION_ORIGIN_RE = re.compile(r"^(moz|chrome)-extension://[A-Za-z0-9\-]+$")

tok = None
model = None
gen_lock = threading.Lock()
args = None


def parse_effort(body):
    """Return thinking effort in [0, 0.99]; 0 means answer directly."""
    eff = body.get("reasoning_effort")
    if eff is None:
        eff = (body.get("chat_template_kwargs") or {}).get("reasoning_effort")
    if eff is None:
        return 0.0
    if isinstance(eff, str):
        key = eff.strip().lower()
        if key not in EFFORT_NAMES:
            raise ValueError(f"Unknown reasoning_effort: {eff}")
        return EFFORT_NAMES[key]
    eff = float(eff)
    if not 0.0 <= eff <= 0.99:
        raise ValueError("reasoning_effort must be in [0, 0.99]")
    return eff


def split_reply(text):
    """Split raw generated text into (thinking, answer)."""
    thinking, answer = [], []
    for seg in SEGMENT_RE.split(text):
        if not seg:
            continue
        is_thinking = seg.startswith("<|content_thinking|>")
        clean = SPECIAL_RE.sub("", seg)
        (thinking if is_thinking else answer).append(clean)
    return "".join(thinking).strip(), "".join(answer).strip()


def generate(messages, body):
    effort = parse_effort(body)
    max_new = body.get("max_completion_tokens") or body.get("max_tokens") or args.default_max_tokens
    max_new = max(1, min(int(max_new), args.max_tokens_cap))
    temperature = body.get("temperature")
    temperature = 1.0 if temperature is None else float(temperature)
    top_p = float(body.get("top_p") or 1.0)
    stop = body.get("stop") or []
    if isinstance(stop, str):
        stop = [stop]

    prompt = tok.apply_chat_template(messages, tokenize=False, reasoning_effort=effort)
    prefill = NO_THINK_PREFILL if effort == 0.0 else ""
    ids = tok(prompt + prefill, add_special_tokens=False, return_tensors="pt").input_ids.to(model.device)

    gen_kwargs = dict(max_new_tokens=max_new, eos_token_id=END_SAMPLING_ID, pad_token_id=tok.pad_token_id)
    if temperature <= 0:
        gen_kwargs.update(do_sample=False)
    else:
        gen_kwargs.update(do_sample=True, temperature=temperature, top_p=top_p)
    if body.get("seed") is not None:
        torch.manual_seed(int(body["seed"]))

    with gen_lock, torch.no_grad():
        out = model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), **gen_kwargs)
    new_ids = out[0, ids.shape[1]:].tolist()
    raw = prefill + tok.decode(new_ids, skip_special_tokens=False)
    thinking, answer = split_reply(raw)

    finish = "stop" if END_SAMPLING_ID in new_ids else "length"
    for s in stop:
        if s and s in answer:
            answer = answer[: answer.index(s)]
            finish = "stop"
    usage = {"prompt_tokens": ids.shape[1], "completion_tokens": len(new_ids),
             "total_tokens": ids.shape[1] + len(new_ids)}
    return thinking, answer, finish, usage


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *a):
        print(f"[{time.strftime('%H:%M:%S')}] {self.address_string()} {fmt % a}", flush=True)

    def _cors(self):
        origin = self.headers.get("Origin", "")
        if EXTENSION_ORIGIN_RE.match(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _send(self, code, obj):
        data = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self._cors()
        self.end_headers()
        self.wfile.write(data)

    def _error(self, code, msg):
        self._send(code, {"error": {"message": msg, "type": "invalid_request_error", "code": code}})

    def _authorized(self):
        if not args.api_key:
            return True
        if self.headers.get("Authorization", "") == f"Bearer {args.api_key}":
            return True
        self._error(401, "Missing or wrong API key")
        return False

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self._cors()
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/")
        if path == "/health":
            return self._send(200, {"status": "ok", "model": MODEL_ID})
        if not self._authorized():
            return
        if path == "/v1/models":
            return self._send(200, {"object": "list", "data": [
                {"id": MODEL_ID, "object": "model", "owned_by": "thinkingmachines"}]})
        self._error(404, f"Unknown path {self.path}")

    def do_POST(self):
        if not self._authorized():
            return
        path = self.path.split("?")[0].rstrip("/")
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError) as e:
            return self._error(400, f"Bad JSON: {e}")
        if body.get("stream"):
            return self._error(400, "Streaming is not supported; send stream=false")

        if path == "/v1/chat/completions":
            messages = body.get("messages")
            if not isinstance(messages, list) or not messages:
                return self._error(400, "messages must be a non-empty list")
        elif path == "/v1/completions":
            if not isinstance(body.get("prompt"), str):
                return self._error(400, "prompt must be a string")
            messages = [{"role": "user", "content": body["prompt"]}]
        else:
            return self._error(404, f"Unknown path {self.path}")

        t0 = time.time()
        try:
            thinking, answer, finish, usage = generate(messages, body)
        except ValueError as e:
            return self._error(400, str(e))
        except Exception as e:  # noqa: BLE001
            return self._error(500, f"{type(e).__name__}: {e}")
        print(f"  generated {usage['completion_tokens']} tokens in {time.time() - t0:.1f}s "
              f"(finish={finish})", flush=True)

        rid = uuid.uuid4().hex[:24]
        if path == "/v1/chat/completions":
            message = {"role": "assistant", "content": answer}
            if thinking:
                message["reasoning_content"] = thinking
            choice = {"index": 0, "message": message, "finish_reason": finish}
            obj = "chat.completion"
        else:
            choice = {"index": 0, "text": answer, "finish_reason": finish}
            obj = "text_completion"
        self._send(200, {"id": f"inkling-{rid}", "object": obj, "created": int(time.time()),
                         "model": MODEL_ID, "choices": [choice], "usage": usage})


def main():
    global tok, model, args
    p = argparse.ArgumentParser(description="Serve Inkling 2 Mini with an OpenAI-compatible API.")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--model", default=MODEL_ID, help="Hub id or local snapshot path.")
    p.add_argument("--api-key", default=None,
                   help="Require 'Authorization: Bearer <key>'. Needed for a non-loopback --host.")
    p.add_argument("--default-max-tokens", type=int, default=4096,
                   help="Reply length when the request does not set max_tokens.")
    p.add_argument("--max-tokens-cap", type=int, default=16384)
    args = p.parse_args()

    try:
        loopback = ipaddress.ip_address(args.host).is_loopback
    except ValueError:
        loopback = args.host == "localhost"
    if not loopback and not args.api_key:
        p.error("Refusing to listen on a non-loopback address without --api-key. "
                "Use the default 127.0.0.1 with an SSH tunnel instead.")

    print(f"Loading {args.model} ...", flush=True)
    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(args.model)
    model = transformers.Inkling2LoopForConditionalGeneration.from_pretrained(
        args.model, dtype=torch.bfloat16).to("cuda").eval()
    print(f"Loaded in {time.time() - t0:.0f}s, GPU memory {torch.cuda.memory_allocated() / 1e9:.1f} GB", flush=True)

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Serving on http://{args.host}:{args.port}/v1 (model id {MODEL_ID})", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
