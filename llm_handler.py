"""Gemini transport with payload-free telemetry and a bounded output."""
import os
from pathlib import Path
from time import perf_counter, sleep

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
import httpx2 as httpx

from utils.logger import log_event


load_dotenv(Path(__file__).with_name(".env"))
DEFAULT_MODEL = "gemini-3.5-flash-lite"


class ProviderError(Exception):
    """An actionable provider error safe to display to the user."""


class LLMHandler:
    def __init__(self, model_name=None, temperature=None, *, api_key=None):
        key = api_key or os.getenv("GEMINI_API_KEY")
        if not key or key == "your_gemini_api_key_here":
            raise ProviderError("Set GEMINI_API_KEY to a Gemini API key in .env.")
        if key.startswith("sk-"):
            raise ProviderError("GEMINI_API_KEY contains a different provider's key. Use a Gemini API key.")
        self.client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=30000))
        self.model_name = model_name or os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
        try:
            self.temperature = float(temperature if temperature is not None else os.getenv("GEMINI_TEMPERATURE", "0.2"))
            if not 0 <= self.temperature <= 2:
                raise ValueError
        except ValueError:
            self.client.close()
            raise ProviderError("Set GEMINI_TEMPERATURE to a number between 0 and 2.") from None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.client.close()

    def _call(self, operation, callback, **metadata):
        for attempt in (1, 2):
            start = perf_counter()
            try:
                result = callback()
                break
            except (errors.APIError, httpx.HTTPError) as exc:
                code = getattr(exc, "code", None)
                log_event("llm", {
                    "operation": operation, "model": self.model_name, "status": "error",
                    "code": code, "attempt": attempt,
                    "latency_ms": round((perf_counter() - start) * 1000), **metadata,
                })
                if code in {503, 504} and attempt == 1:
                    sleep(0.5)
                    continue
                messages = {
                    400: "Gemini rejected the request. Check the API key and model configuration.",
                    401: "Gemini rejected the API key. Check GEMINI_API_KEY.",
                    403: "Gemini denied access. Check the API key and project permissions.",
                    404: "Gemini could not find the configured model. Check GEMINI_MODEL and project access.",
                    429: "Gemini quota or rate limit was reached. Try again later or check your project quota.",
                }
                raise ProviderError(messages.get(code, "Gemini is temporarily unavailable. Please try again.")) from None
        usage = getattr(result, "usage_metadata", None)
        log_event("llm", {
            "operation": operation, "model": self.model_name, "status": "ok",
            "attempt": attempt,
            "temperature": self.temperature,
            "latency_ms": round((perf_counter() - start) * 1000),
            "input_tokens": (getattr(usage, "prompt_token_count", None) or 0),
            "output_tokens": (getattr(usage, "candidates_token_count", None) or 0),
            "thinking_tokens": (getattr(usage, "thoughts_token_count", None) or 0),
            "counted_tokens": getattr(result, "total_tokens", None),
            **metadata,
        })
        return result

    def count_tokens(self, prompt):
        result = self._call("count_tokens", lambda: self.client.models.count_tokens(
            model=self.model_name, contents=prompt,
        ))
        if result.total_tokens is None:
            raise ProviderError("Gemini could not verify the context budget. Please try again.")
        return result.total_tokens

    def generate(self, prompt, *, cut_log):
        thinking_config = (
            types.ThinkingConfig(thinking_level=types.ThinkingLevel.MINIMAL)
            if self.model_name.startswith("gemini-3")
            else types.ThinkingConfig(thinking_budget=0)
        )
        result = self._call("generate", lambda: self.client.models.generate_content(
            model=self.model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=self.temperature,
                max_output_tokens=400,
                response_mime_type="application/json",
                thinking_config=thinking_config,
            ),
        ), cut_log=cut_log)
        usage = result.usage_metadata
        if usage and (usage.prompt_token_count or 0) > 2600:
            raise ProviderError("Gemini reported a context budget mismatch. Please shorten your request.")
        return result.text or ""
