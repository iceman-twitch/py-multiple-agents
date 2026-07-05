"""Pluggable AI backends.

The framework never talks to a model directly; instead every agent holds a
reference to an :class:`AIBackend`. This indirection lets the same agent code be
powered by a cloud API, a local model, or a deterministic stub depending purely
on configuration.

All backends expose the same coroutine-based interface::

    await backend.generate(prompt, context) -> str
    await backend.analyze_image(image_path, question) -> str

Concrete backends that depend on optional third-party packages import those
packages lazily inside their methods, so simply importing this module never
requires ``openai``, ``anthropic`` or ``torch`` to be installed.
"""

from __future__ import annotations

import abc
import asyncio
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger("mas.ai_backend")


class AIBackend(abc.ABC):
    """Abstract base class for all AI backends."""

    def __init__(self, name: str = "backend", **options: Any) -> None:
        self.name = name
        self.options = options
        # Common generation knobs; concrete backends may use a subset.
        self.model = options.get("model")
        self.temperature = float(options.get("temperature", 0.7))
        self.max_tokens = int(options.get("max_tokens", 1024))
        self.system_prompt = options.get("system_prompt", "")

    @abc.abstractmethod
    async def generate(self, prompt: str, context: Optional[Dict[str, Any]] = None) -> str:
        """Return generated text for ``prompt`` given optional ``context``."""

    async def analyze_image(self, image_path: str, question: str) -> str:
        """Answer ``question`` about the image at ``image_path``.

        The default implementation degrades gracefully so backends without
        vision support still return something useful.
        """
        return (
            f"[{self.name}] Image analysis is not supported by this backend. "
            f"Cannot answer '{question}' about {image_path}."
        )

    async def close(self) -> None:
        """Release any resources held by the backend (override as needed)."""
        return None


# ----------------------------------------------------------------------------
# Stub backend – deterministic, dependency free.
# ----------------------------------------------------------------------------
class StubBackend(AIBackend):
    """A deterministic backend used for offline demos and testing.

    It inspects the prompt for a handful of keywords and returns canned,
    structured responses. Because it depends on nothing, the entire system can
    run end-to-end with no API keys or model downloads.
    """

    def __init__(self, name: str = "stub", **options: Any) -> None:
        super().__init__(name=name, **options)
        self._canned: Dict[str, str] = options.get("responses", {})

    async def generate(self, prompt: str, context: Optional[Dict[str, Any]] = None) -> str:
        # Simulate a tiny bit of "thinking" latency so the async scheduler
        # actually interleaves agents during the demo.
        await asyncio.sleep(0.01)
        lowered = prompt.lower()

        for key, response in self._canned.items():
            if key.lower() in lowered:
                return response

        role = (context or {}).get("role", "agent")
        # Provide topical, deterministic answers for the game-dev workflow.
        if "design document" in lowered or "game design" in lowered:
            return (
                "Game concept: 'Cavern Escape', a text adventure. The player "
                "navigates rooms, collects a key and a torch, and escapes a "
                "cavern before the torch burns out. Core loop: read room -> "
                "choose action -> update state. Win condition: reach the exit "
                "with the key."
            )
        if "architecture" in lowered:
            return (
                "Architecture: a single-process Python app. Modules: "
                "`engine.py` (game loop + state), `world.py` (rooms/items data), "
                "`main.py` (entry point). No external dependencies; pure stdlib "
                "so it runs anywhere."
            )
        if "test" in lowered:
            return (
                "Test plan: verify the world graph is connected, that the key "
                "unlocks the exit, and that an invalid command is rejected "
                "without crashing."
            )
        return (
            f"[stub:{role}] Acknowledged. Produced a deterministic result for "
            f"the request: {prompt[:80].strip()}..."
        )


# ----------------------------------------------------------------------------
# OpenAI backend
# ----------------------------------------------------------------------------
class OpenAIBackend(AIBackend):
    """Backend backed by the OpenAI Python SDK (v1+)."""

    def __init__(self, name: str = "openai", **options: Any) -> None:
        super().__init__(name=name, **options)
        self.model = self.model or "gpt-4o-mini"
        key_env = options.get("api_key_env", "OPENAI_API_KEY")
        self.api_key = options.get("api_key") or os.environ.get(key_env)
        self._client = None
        if not self.api_key:
            raise RuntimeError(
                f"OpenAIBackend requires an API key (env var '{key_env}')."
            )

    def _get_client(self):
        if self._client is None:
            from openai import AsyncOpenAI  # lazy import

            self._client = AsyncOpenAI(api_key=self.api_key)
        return self._client

    async def generate(self, prompt: str, context: Optional[Dict[str, Any]] = None) -> str:
        client = self._get_client()
        messages = []
        system = self.system_prompt or (context or {}).get("system_prompt")
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        resp = await client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        return resp.choices[0].message.content or ""

    async def analyze_image(self, image_path: str, question: str) -> str:
        import base64

        client = self._get_client()
        with open(image_path, "rb") as fh:
            b64 = base64.b64encode(fh.read()).decode()
        resp = await client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": question},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{b64}"},
                        },
                    ],
                }
            ],
            max_tokens=self.max_tokens,
        )
        return resp.choices[0].message.content or ""


# ----------------------------------------------------------------------------
# Anthropic / Claude backend
# ----------------------------------------------------------------------------
class ClaudeBackend(AIBackend):
    """Backend backed by the Anthropic Python SDK."""

    def __init__(self, name: str = "claude", **options: Any) -> None:
        super().__init__(name=name, **options)
        self.model = self.model or "claude-sonnet-5"
        key_env = options.get("api_key_env", "ANTHROPIC_API_KEY")
        self.api_key = options.get("api_key") or os.environ.get(key_env)
        self._client = None
        if not self.api_key:
            raise RuntimeError(
                f"ClaudeBackend requires an API key (env var '{key_env}')."
            )

    def _get_client(self):
        if self._client is None:
            from anthropic import AsyncAnthropic  # lazy import

            self._client = AsyncAnthropic(api_key=self.api_key)
        return self._client

    async def generate(self, prompt: str, context: Optional[Dict[str, Any]] = None) -> str:
        client = self._get_client()
        system = self.system_prompt or (context or {}).get("system_prompt", "")
        resp = await client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            system=system or "You are a helpful assistant.",
            messages=[{"role": "user", "content": prompt}],
        )
        # Concatenate all text blocks in the response.
        return "".join(
            block.text for block in resp.content if getattr(block, "type", "") == "text"
        )


# ----------------------------------------------------------------------------
# Local model backend (Hugging Face transformers)
# ----------------------------------------------------------------------------
class LocalModelBackend(AIBackend):
    """Backend that loads a local text-generation model via transformers.

    Runs on CPU or GPU and supports 4-bit / 8-bit quantization so large models
    fit on modest GPUs (e.g. a 7B instruct model in ~5 GB VRAM with 4-bit).

    Config options (all optional)
    -----------------------------
    model_path:   HF repo id (e.g. "mistralai/Mistral-7B-Instruct-v0.2") or a
                  local folder path. Defaults to ``model`` or "gpt2".
    device:       "cuda"/"gpu" or "cpu". "auto" (default) uses the GPU if one is
                  available, otherwise the CPU.
    load_in_4bit: True to quantize to 4-bit (needs ``bitsandbytes`` + GPU).
    load_in_8bit: True to quantize to 8-bit (needs ``bitsandbytes`` + GPU).
    dtype:        "float16" (default on GPU), "bfloat16", or "float32".
    use_chat_template: True (default) formats prompts with the model's chat
                  template when it has one -- correct for instruct models.

    The heavy imports (``torch``/``transformers``) happen lazily on first use so
    the module remains importable without them installed.
    """

    def __init__(self, name: str = "local", **options: Any) -> None:
        super().__init__(name=name, **options)
        self.model = self.model or "gpt2"
        self.model_path = options.get("model_path", self.model)
        self.device = options.get("device", "auto")
        self.load_in_4bit = bool(options.get("load_in_4bit", False))
        self.load_in_8bit = bool(options.get("load_in_8bit", False))
        self.dtype = options.get("dtype", "float16")
        self.use_chat_template = bool(options.get("use_chat_template", True))
        self._tokenizer = None
        self._model = None

    def _resolve_device(self):
        import torch

        if self.device in ("cuda", "gpu"):
            if not torch.cuda.is_available():
                logger.warning(
                    "device='%s' requested but CUDA is not available; using CPU. "
                    "Install a CUDA build of torch (see requirements.txt).",
                    self.device,
                )
                return "cpu"
            return "cuda"
        if self.device == "cpu":
            return "cpu"
        # "auto"
        return "cuda" if torch.cuda.is_available() else "cpu"

    def _load(self):
        if self._model is not None:
            return
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        device = self._resolve_device()
        dtype = {
            "float16": torch.float16,
            "bfloat16": torch.bfloat16,
            "float32": torch.float32,
        }.get(self.dtype, torch.float16 if device == "cuda" else torch.float32)

        model_kwargs: Dict[str, Any] = {}
        if (self.load_in_4bit or self.load_in_8bit) and device == "cuda":
            # Quantized load via bitsandbytes; device placement is automatic.
            from transformers import BitsAndBytesConfig

            model_kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=self.load_in_4bit,
                load_in_8bit=self.load_in_8bit and not self.load_in_4bit,
                bnb_4bit_compute_dtype=torch.float16,
                bnb_4bit_quant_type="nf4",
            )
            model_kwargs["device_map"] = "auto"
        elif device == "cuda":
            model_kwargs["torch_dtype"] = dtype
            model_kwargs["device_map"] = "auto"
        else:
            model_kwargs["torch_dtype"] = torch.float32

        logger.info(
            "Loading local model '%s' on %s (4bit=%s 8bit=%s)...",
            self.model_path, device, self.load_in_4bit, self.load_in_8bit,
        )
        self._tokenizer = AutoTokenizer.from_pretrained(self.model_path)
        self._model = AutoModelForCausalLM.from_pretrained(self.model_path, **model_kwargs)
        # Non-quantized CPU/GPU models are not moved by device_map; do it here.
        if "device_map" not in model_kwargs and device != "cpu":
            self._model = self._model.to(device)
        self._device = device

    def _build_input(self, prompt: str, context: Optional[Dict[str, Any]]):
        tok = self._tokenizer
        system = self.system_prompt or (context or {}).get("system_prompt", "")
        if self.use_chat_template and getattr(tok, "chat_template", None):
            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})
            text = tok.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
        else:
            text = (f"{system}\n\n{prompt}" if system else prompt)
        return tok(text, return_tensors="pt").to(self._model.device), text

    async def generate(self, prompt: str, context: Optional[Dict[str, Any]] = None) -> str:
        self._load()

        def _run() -> str:
            import torch

            inputs, rendered = self._build_input(prompt, context)
            with torch.no_grad():
                out = self._model.generate(
                    **inputs,
                    max_new_tokens=self.max_tokens,
                    do_sample=self.temperature > 0,
                    temperature=max(self.temperature, 1e-4),
                    pad_token_id=self._tokenizer.eos_token_id,
                )
            # Decode only the newly generated tokens (skip the prompt).
            new_tokens = out[0][inputs["input_ids"].shape[1]:]
            return self._tokenizer.decode(new_tokens, skip_special_tokens=True).strip()

        # Model inference is blocking; run it off the event loop.
        return await asyncio.to_thread(_run)


# ----------------------------------------------------------------------------
# Factory
# ----------------------------------------------------------------------------
_BACKENDS = {
    "stub": StubBackend,
    "openai": OpenAIBackend,
    "claude": ClaudeBackend,
    "anthropic": ClaudeBackend,
    "local": LocalModelBackend,
}


def create_backend(config: Optional[Dict[str, Any]]) -> AIBackend:
    """Create a backend from a config dict, falling back to the stub.

    ``config`` looks like::

        {"type": "openai", "model": "gpt-4o-mini", "api_key_env": "OPENAI_API_KEY"}

    If the requested backend cannot be constructed (missing key, missing
    dependency, unknown type) a warning is logged and a :class:`StubBackend` is
    returned so the system keeps running.
    """
    config = dict(config or {})
    btype = (config.pop("type", None) or "stub").lower()
    cls = _BACKENDS.get(btype)
    if cls is None:
        logger.warning("Unknown backend type '%s'; using stub.", btype)
        return StubBackend(name=f"stub-fallback({btype})")
    try:
        return cls(**config)
    except Exception as exc:  # noqa: BLE001 - deliberate graceful degradation
        logger.warning(
            "Could not initialise '%s' backend (%s); falling back to stub.",
            btype,
            exc,
        )
        return StubBackend(name=f"stub-fallback({btype})")
