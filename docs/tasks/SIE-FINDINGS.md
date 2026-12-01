# SIE probe results: 2026-12-01 (supervisor)

Account catalogue: 54 models (`SIE.list_models()`). Probe: `apps/api/scripts/sie_probe.py` with a blurred, rotated LR photo (English + one Hindi line), a text bill PDF and a gTTS Hindi voice note.

## Results
| Capability | Model | Result | Latency (warm) |
|---|---|---|---|
| Classify (en/hi) | `knowledgator/gliclass-instruct-large-v1.0` | ✅ bill_pdf 0.94 / 0.97 | 0.5–2 s |
| OCR on blurred photo | `zai-org/GLM-OCR` | ✅ English perfect (LR no., truck, route, weight). ⚠️ Hindi line garbled ("नासिक डिपो — 2 ड्रॉप" → "नागरिक डिपो — 2 इंडिप") | 0.8 s |
| PDF → text | `docling` | ✅ | 0.8 s |
| Hindi speech-to-text | `openai/whisper-large-v3-turbo` | ✅ near-perfect Devanagari ("भाईया… दो दिन रुके थे, डिटेंशन का बिल…") | 2.2 s |
| Embeddings (en/hi) | `BAAI/bge-m3` | ✅ dim 1024 (matches migration) | 0.45 s |
| Rerank (en/hi) | `Qwen/Qwen3-Reranker-0.6B` | ✅ right answer 0.998 vs 0.06 (en), 0.999 vs 0.02 (hi) | 0.4–0.6 s |
| Translate en↔hi | `Qwen/Qwen3.8-27B-FP8` (chat) | ✅ | 1.5 s |
| Guard (LLM-as-judge) | `Qwen/Qwen3.8-27B-FP8` (chat) | ✅ returns {safe, reasons} | 3–4 s |
| Schema extraction | `fastino/gliner2-large-v1` | ⚠️ **only string / string-enum / array-of-strings properties**. Works with an all-string flat schema (`{'lr_no':'458821','freight':'18400'}`); can't do nested line tables | 0.3 s |
| Line-table extraction | `Qwen/Qwen3.8-27B-FP8` chat + `response_format: json_schema` | ✅ all 4 lines, exact amounts | 4.7 s |
| (same) | `Qwen/Qwen3.5-4B` | ✅ correct but **187 s** (cold start). Don't use for the interactive path | — |

## Decisions (apply these)
1. **Extraction:** flat fields (LR no., truck no., dates, weight, POD times) → GLiNER2 with an **all-string schema**, then cast and validate in Pydantic. **Bill line tables** → SIE-hosted LLM (`Qwen/Qwen3.8-27B-FP8`) with a JSON schema. Both still count as SIE.
2. **SIE hosts LLMs**, so the `LLMClient` `sie:` provider (`sie:Qwen/Qwen3.8-27B-FP8`) is the **default** for decide and reply. Other `sie:` candidates for the eval: `deepseek-ai/DeepSeek-V4.1-Flash-1017`, `google/gemma-4-31B-it:h100-96k-hires-out8k-no-spec`, `zai-org/GLM-5.3-Flash:relay`. OpenRouter/Anthropic stay optional.
3. **Guard:** use the dedicated guard models first: `Qwen/Qwen3Guard-Gen-4B` (or `ibm-granite/granite-guardian-3.0-2b` / `fastino/gliguard-LLMGuardrails-300M`), plus `superlinked/pii-redact` to catch leaked phone numbers or GSTINs, plus our code policy checks. The LLM-as-judge is a fallback.
4. **Translate:** try `tencent/Hy-MT2-1.8B` or `google/madlad400-3b-mt` (dedicated MT, cheaper) against the 27B chat model in the eval.
5. **Decide candidate:** `fastino/GLiNER2.5-Decide` exists. Try it for verdict selection in the eval (cheapest).
6. **Hindi OCR is the weak spot.** Mitigation: try `lightonai/LightOnOCR-3-4B` on Hindi regions; and the design already avoids depending on Hindi handwriting: key fields (LR no., truck no., amounts, times) are Latin digits. Keep the voice note (Whisper) as the main Hindi input.
7. **Classify model** in `.env` is now `knowledgator/gliclass-instruct-large-v1.0` (the config default `gliclass-small-v1.0` isn't in the catalogue). Rerank `Qwen/Qwen3-Reranker-0.6B`. Extract `fastino/gliner2-large-v1`. Chat `Qwen/Qwen3.8-27B-FP8`.
8. With `SIE_API_KEY` set, `OFFLINE_MODE=auto` now resolves to **online**. Tests must force `OFFLINE_MODE=1`.
