"""OpenAI-compatible LLM client with runtime hot-switch, budget guard, and offline fallback."""
from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx


def load_dotenv(path: Path | None = None) -> None:
    """Minimal .env loader (does not overwrite existing environment variables)."""
    candidates = [path] if path else [Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env"]
    for file in candidates:
        if not file or not file.is_file():
            continue
        for raw in file.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
        break


@dataclass
class LLMConfig:
    base_url: str = ""
    api_key: str = ""
    model: str = "gpt-4o-mini"
    max_calls: int = 200
    max_tokens: int = 500_000
    timeout_s: float = 45.0

    @classmethod
    def from_env(cls) -> "LLMConfig":
        load_dotenv()
        return cls(
            base_url=os.getenv("SAIG_LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
            api_key=os.getenv("SAIG_LLM_API_KEY", "").strip(),
            model=os.getenv("SAIG_LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
            max_calls=max(1, int(os.getenv("SAIG_LLM_MAX_CALLS", "200"))),
            max_tokens=max(1000, int(os.getenv("SAIG_LLM_MAX_TOKENS", "500000"))),
        )

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.api_key and self.model)

    def public_dict(self) -> dict[str, Any]:
        masked = f"{self.api_key[:4]}***{self.api_key[-3:]}" if len(self.api_key) >= 8 else ("已设置" if self.api_key else "")
        return {
            "base_url": self.base_url,
            "model": self.model,
            "api_key_masked": masked,
            "configured": self.configured,
            "max_calls": self.max_calls,
            "max_tokens": self.max_tokens,
        }


@dataclass
class UsageTracker:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    last_latency_ms: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def check_budget(self, config: LLMConfig) -> None:
        with self._lock:
            if self.calls >= config.max_calls:
                raise RuntimeError(f"已触发模型调用次数熔断上限 ({config.max_calls})")
            if self.total_tokens >= config.max_tokens:
                raise RuntimeError(f"已触发 Token 额度熔断上限 ({config.max_tokens})")

    def record(self, usage: dict[str, Any], latency_ms: int) -> None:
        with self._lock:
            self.calls += 1
            p = int(usage.get("prompt_tokens") or 0)
            c = int(usage.get("completion_tokens") or 0)
            t = int(usage.get("total_tokens") or (p + c))
            self.prompt_tokens += p
            self.completion_tokens += c
            self.total_tokens += t
            self.last_latency_ms = latency_ms

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return {
                "calls": self.calls,
                "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                "total_tokens": self.total_tokens,
                "last_latency_ms": self.last_latency_ms,
            }


class LLMClient:
    """Thin OpenAI-compatible client with hot-swappable credentials for on-site quotas."""

    def __init__(self, config: LLMConfig | None = None):
        self.config = config or LLMConfig.from_env()
        self.usage = UsageTracker()

    def update_config(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        max_calls: int | None = None,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        if base_url is not None and base_url.strip():
            url = base_url.strip().rstrip("/")
            if not url.startswith(("http://", "https://")):
                raise ValueError("base_url 必须以 http:// 或 https:// 开头")
            if self.config.base_url != url:
                self.config.api_key = ""  # Never forward existing credentials to another endpoint.
            self.config.base_url = url
        if api_key is not None and api_key.strip():
            self.config.api_key = api_key.strip()
        if model is not None and model.strip():
            self.config.model = model.strip()
        if max_calls is not None and max_calls > 0:
            self.config.max_calls = int(max_calls)
        if max_tokens is not None and max_tokens >= 1000:
            self.config.max_tokens = int(max_tokens)
        return self.status()

    def status(self) -> dict[str, Any]:
        return {**self.config.public_dict(), "usage": self.usage.snapshot()}

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float = 0.2,
        json_mode: bool = False,
        max_tokens: int = 1200,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        if not self.config.configured:
            return {"ok": False, "mode": "offline", "content": "", "tool_calls": [], "error": "未配置模型 API Key，已切为本地模式"}
        self.usage.check_budget(self.config)
        endpoint = f"{self.config.base_url}/chat/completions"
        payload: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if self.config.base_url.rstrip("/") in {"https://api.deepseek.com", "https://api.deepseek.com/v1"}:
            payload["thinking"] = {"type": "disabled"}
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        if tools:
            payload["tools"] = tools
            if tool_choice is not None:
                payload["tool_choice"] = tool_choice
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        started = time.perf_counter()
        try:
            with httpx.Client(timeout=self.config.timeout_s) as client:
                resp = client.post(endpoint, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            return {"ok": False, "mode": "error", "content": "", "tool_calls": [], "error": str(exc)}
        latency_ms = int((time.perf_counter() - started) * 1000)
        usage = data.get("usage") or {}
        self.usage.record(usage, latency_ms)
        choices = data.get("choices") or []
        message = (choices[0].get("message") or {}) if choices else {}
        content = message.get("content") or ""
        return {
            "ok": True,
            "mode": "llm",
            "content": content.strip(),
            "tool_calls": message.get("tool_calls") or [],
            "message": message,
            "usage": usage,
            "latency_ms": latency_ms,
        }

    def chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.1,
        max_tokens: int = 1200,
    ) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        res = self.chat(messages, temperature=temperature, json_mode=True, max_tokens=max_tokens)
        if not res["ok"]:
            return None, res
        parsed = extract_json_object(res["content"])
        if parsed is None:
            res = {**res, "ok": False, "error": "模型未返回有效 JSON"}
        return parsed, res


def extract_json_object(text: str) -> dict[str, Any] | None:
    """Parse JSON even if wrapped in markdown code fences."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.S).strip()
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.S)
        if not match:
            return None
        try:
            obj = json.loads(match.group(0))
            return obj if isinstance(obj, dict) else None
        except json.JSONDecodeError:
            return None
