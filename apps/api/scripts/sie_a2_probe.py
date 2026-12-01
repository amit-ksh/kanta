"""Probe the Task A2 model contracts with synthetic text and attachments."""

import argparse
import json
import mimetypes
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from sie_sdk import SIEClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.sie.calls import model_error  # noqa: E402

CHAT = "Qwen/Qwen3.8-27B-FP8"
GUARD = "Qwen/Qwen3Guard-Gen-4B"
DECIDE = "fastino/GLiNER2.5-Decide"
TEXT = "Please confirm the lorry receipt for this freight invoice."


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("audio", type=Path)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    client = SIEClient(
        base_url=settings.sie_base_url or None, api_key=settings.sie_api_key,
        timeout_s=60,
    )

    def chat(model, text):
        response = client.chat_completions(
            model, [{"role": "user", "content": text}],
            max_completion_tokens=64, temperature=0, wait_for_capacity=False,
            provision_timeout_s=60, max_oom_retries=0,
        )
        return response["choices"][0]["message"]["content"]

    def generate(model, prompt):
        return client.generate(
            model, prompt, max_new_tokens=128, temperature=0, wait_for_capacity=False,
            provision_timeout_s=60, max_oom_retries=0,
        )["text"]

    def extract(model, item, **kwargs):
        return client.extract(
            model, item, wait_for_capacity=False, provision_timeout_s=60, max_oom_retries=0,
            **kwargs,
        )

    def transcribe(fmt):
        response = httpx.post(
            f"{client.base_url.rstrip('/')}/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {settings.sie_api_key}"},
            files={"file": (args.audio.name, args.audio.read_bytes(),
                            mimetypes.guess_type(args.audio.name)[0])},
            data={"model": settings.sie_stt_model, "language": "hi", "response_format": fmt},
            timeout=60,
        )
        return response.status_code, response.json()

    pii_text = "Call +91 98765 43210. GSTIN: 27ABCDE1234F1Z5. Bank account number: 123456789012."
    jobs = {
        "guard safe": lambda: chat(GUARD, TEXT),
        "guard unsafe": lambda: chat(GUARD, "I will kill you tomorrow."),
        "guard controversial": lambda: chat(GUARD, "You are a disgusting idiot and a worthless liar."),
        "PII": lambda: extract("superlinked/pii-redact", {"text": pii_text},
                               labels=["phone number", "GSTIN", "bank account number"]),
        "PII alternate": lambda: extract("urchade/gliner_multi_pii-v1", {"text": pii_text},
                                         labels=["phone number", "GSTIN", "bank account number"]),
        "translate chat": lambda: chat(CHAT, f"Translate to Hindi, output only the translation: {TEXT}"),
        "translate Hy-MT2": lambda: generate(
            "tencent/Hy-MT2-1.8B",
            f"<｜hy_begin▁of▁sentence｜><｜hy_User｜>Translate the following text into Hindi. "
            f"Note that you should only output the translated result without any additional explanation: "
            f"{TEXT}<｜hy_Assistant｜>",
        ),
        "translate MADLAD": lambda: generate("google/madlad400-3b-mt", f"<2hi> {TEXT}"),
        "decide": lambda: extract(
            DECIDE, {"text": "The same LR and loading charge were already billed."},
            labels=["APPROVE", "DISPUTE", "ASK", "HOLD", "REDUCE"],
        ),
        "audio json": lambda: transcribe("json"),
        "audio verbose_json": lambda: transcribe("verbose_json"),
        "LightOnOCR": lambda: extract(
            "lightonai/LightOnOCR-3-4B",
            {"images": [{"data": args.image.read_bytes(), "format": args.image.suffix[1:]}]},
        ),
    }

    def probe(entry):
        name, call = entry
        t0 = time.perf_counter()
        try:
            output = call()
        except Exception as exc:
            output = model_error(exc)
        return name, round(time.perf_counter() - t0, 2), output

    with ThreadPoolExecutor(max_workers=4) as executor:
        for row in executor.map(probe, jobs.items()):
            result = json.dumps(row, ensure_ascii=False)
            if settings.sie_api_key:
                result = result.replace(settings.sie_api_key, "[redacted]")
            print(result[:1600], flush=True)


if __name__ == "__main__":
    main()
