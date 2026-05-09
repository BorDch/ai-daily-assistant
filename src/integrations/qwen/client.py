from __future__ import annotations

import json
import os
import ssl
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass
class QwenConfig:
    endpoint: str = "https://your-qwen-endpoint/v1"
    token: Optional[str] = None
    model: str = "Qwen/Qwen2.5-32B"
    max_new_tokens: int = 512
    temperature: float = 0.0
    top_p: Optional[float] = None
    timeout: int = 20
    verify_ssl: bool = False  # keep relaxed SSL for internal clusters; tighten in prod
    api_format: str = "auto"  # "auto", "openai", or "tgi"


class QwenClient:
    """HTTP client for Qwen inference API."""

    def __init__(self, config: Optional[QwenConfig] = None):
        self.config = config or QwenConfig()
        endpoint = (self.config.endpoint or "").rstrip("/")
        
        # Auto-detect API format based on endpoint URL
        if self.config.api_format == "auto":
            if "/v1/chat/completions" in endpoint or endpoint.endswith("/v1"):
                self.api_format = "openai"
                # Normalize OpenAI endpoint: auto-append /chat/completions if needed
                if "chat/completions" not in endpoint:
                    if endpoint.endswith("/v1") or endpoint.endswith("v1"):
                        endpoint = f"{endpoint}/chat/completions"
            else:
                self.api_format = "tgi"
        else:
            self.api_format = self.config.api_format
        
        self.config.endpoint = endpoint

        self.token = self.config.token or os.environ.get("QWEN_API_TOKEN")
        if not self.token:
            raise ValueError("Qwen token is required (pass in config or set QWEN_API_TOKEN).")

    def infer(self, prompt: str) -> Tuple[int, str]:
        if self.api_format == "tgi":
            # HuggingFace TGI format: {"inputs": "...", "parameters": {...}}
            payload = {
                "inputs": prompt,
                "parameters": {
                    "max_new_tokens": self.config.max_new_tokens,
                    "temperature": self.config.temperature,
                    "do_sample": self.config.temperature > 0,
                }
            }
            if self.config.top_p is not None:
                payload["parameters"]["top_p"] = self.config.top_p
        else:
            # OpenAI format: {"model": "...", "messages": [...], ...}
            payload = {
                "model": self.config.model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": self.config.max_new_tokens,
                "temperature": self.config.temperature,
            }
            if self.config.top_p is not None:
                payload["top_p"] = self.config.top_p
        
        data = json.dumps(payload).encode("utf-8")
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }
        request = urllib.request.Request(
            self.config.endpoint, data=data, headers=headers, method="POST"
        )
        context = None
        if not self.config.verify_ssl:
            context = ssl._create_unverified_context()

        backoff = 1.0
        last_error: Optional[Exception] = None

        for attempt in range(3):
            try:
                with urllib.request.urlopen(
                    request, timeout=self.config.timeout, context=context
                ) as response:
                    status = response.getcode()
                    body = response.read().decode("utf-8")
                    return status, body
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="ignore")
                last_error = RuntimeError(f"Qwen HTTP error {exc.code}: {detail}")
            except urllib.error.URLError as exc:
                last_error = RuntimeError(f"Qwen network error: {exc}")

            if attempt < 2:
                time.sleep(backoff)
                backoff *= 2

        assert last_error is not None
        raise last_error


__all__ = ["QwenClient", "QwenConfig"]
