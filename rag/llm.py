"""答案生成用的 LLM providers。

- EchoClient：不接模型，返回固定提示；用于先跑通检索/上下文/引用流程。
- OpenAIChatClient：OpenAI 兼容的 /chat/completions，适配 vLLM、Ollama、LM Studio、
  DashScope 兼容模式等。
- LocalChatClient：本地 transformers 生成模型（Qwen 等带 chat template 的模型）。
"""

from __future__ import annotations

import re
from pathlib import Path

from .config import (
    LLM_API_KEY,
    LLM_BASE_URL,
    LLM_DEVICE_MAP,
    LLM_ENABLE_THINKING,
    LLM_LOAD_IN_4BIT,
    LLM_MAX_TOKENS,
    LLM_MODEL,
    LLM_MODEL_PATH,
    LLM_TEMPERATURE,
)


class LLMError(RuntimeError):
    pass


class EchoClient:
    """不接模型：验证检索 → 上下文 → 引用链路。"""

    provider = "echo"
    model = "echo"

    def chat(self, messages: list[dict], *, temperature: float = 0.0, max_tokens: int = 0) -> str:
        user = next((message.get("content", "") for message in reversed(messages) if message.get("role") == "user"), "")
        match = re.search(r"chunkId:\s*([^\]\s]+)", user)
        cite = f" 示例来源 [{match.group(1)}]。" if match else ""
        return (
            "echo: 已完成检索并组装上下文；请配置 RAG_LLM_BACKEND=openai 或 local 生成真实答案。"
            f"{cite}"
        )


class OpenAIChatClient:
    provider = "openai"

    def __init__(
        self,
        *,
        base_url: str = LLM_BASE_URL,
        model: str = LLM_MODEL,
        api_key: str = LLM_API_KEY,
        timeout: float = 180.0,
    ) -> None:
        if not model or "REPLACE_WITH" in model:
            raise LLMError(
                "LLM 模型未配置。请设置 RAG_LLM_MODEL（以及 RAG_LLM_BASE_URL），"
                "或使用 --provider echo 先验证流程。"
            )
        if not base_url:
            raise LLMError("RAG_LLM_BASE_URL 为空")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def chat(self, messages: list[dict], *, temperature: float = 0.0, max_tokens: int = LLM_MAX_TOKENS) -> str:
        import httpx

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        try:
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
        except Exception as exc:  # noqa: BLE001
            raise LLMError(f"LLM 请求失败：{type(exc).__name__}: {exc}") from exc

        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except Exception as exc:  # noqa: BLE001
            raise LLMError(f"LLM 返回格式异常：{response.text[:300]}") from exc
        return str(content or "").strip()


class LocalChatClient:
    provider = "local"

    def __init__(
        self,
        *,
        model_path: str = LLM_MODEL_PATH,
        device: str = "auto",
        max_new_tokens: int = LLM_MAX_TOKENS,
        enable_thinking: bool = False,
        load_in_4bit: bool = LLM_LOAD_IN_4BIT,
        device_map: str = LLM_DEVICE_MAP,
    ) -> None:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        if not model_path or "REPLACE_WITH" in model_path:
            raise LLMError(
                "本地生成模型未配置。请设置 RAG_LLM_MODEL_PATH，"
                "或使用 --provider echo / openai。"
            )
        local_only = Path(model_path).exists()
        if not local_only and "/" not in model_path:
            raise FileNotFoundError(f"模型路径不存在，且不像 Hugging Face 仓库名：{model_path}")

        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device
        dtype = torch.float32
        if device.startswith("cuda"):
            dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16

        self.tokenizer = AutoTokenizer.from_pretrained(
            model_path, local_files_only=local_only, trust_remote_code=False
        )
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token

        if load_in_4bit:
            if not device.startswith("cuda"):
                raise LLMError("4-bit 量化需要 CUDA 设备；请使用 --device cuda")
            from transformers import BitsAndBytesConfig

            compute_dtype = (
                torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
            )
            quantization_config = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=compute_dtype,
                bnb_4bit_use_double_quant=True,
            )
            self.model = AutoModelForCausalLM.from_pretrained(
                model_path,
                quantization_config=quantization_config,
                device_map=device_map or "auto",
                local_files_only=local_only,
                trust_remote_code=False,
                low_cpu_mem_usage=True,
            ).eval()
            self.input_device = next(self.model.parameters()).device
        else:
            self.model = (
                AutoModelForCausalLM.from_pretrained(
                    model_path, dtype=dtype, local_files_only=local_only, trust_remote_code=False
                )
                .to(device)
                .eval()
            )
            self.input_device = torch.device(device)
        self.device = device
        self.load_in_4bit = bool(load_in_4bit)
        self.model_path = model_path
        self.max_new_tokens = max_new_tokens
        self.enable_thinking = enable_thinking

    def _prompt(self, messages: list[dict]) -> str:
        if getattr(self.tokenizer, "chat_template", None):
            kwargs = {"tokenize": False, "add_generation_prompt": True}
            if not self.enable_thinking:
                kwargs["enable_thinking"] = False
            try:
                return self.tokenizer.apply_chat_template(messages, **kwargs)
            except Exception:  # noqa: BLE001 - 非 Qwen3 模板可能不认识 enable_thinking
                return self.tokenizer.apply_chat_template(
                    messages, tokenize=False, add_generation_prompt=True
                )
        return "\n\n".join(f"{message['role']}: {message['content']}" for message in messages) + "\nassistant:"

    @staticmethod
    def _strip_thinking(text: str) -> str:
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
        if "<think>" in text:
            text = text.split("<think>")[0]
        return text.strip()

    def chat(self, messages: list[dict], *, temperature: float = 0.0, max_tokens: int = 0) -> str:
        import torch

        prompt = self._prompt(messages)
        inputs = self.tokenizer(prompt, return_tensors="pt").to(self.input_device)
        kwargs = {
            "max_new_tokens": max_tokens or self.max_new_tokens,
            "do_sample": temperature > 0,
            "pad_token_id": self.tokenizer.eos_token_id,
        }
        if temperature > 0:
            kwargs["temperature"] = temperature
        with torch.inference_mode():
            output = self.model.generate(**inputs, **kwargs)
        generated = output[0][inputs["input_ids"].shape[1] :]
        text = self.tokenizer.decode(generated, skip_special_tokens=True)
        return self._strip_thinking(text)


def build_llm_client(
    provider: str,
    *,
    base_url: str = LLM_BASE_URL,
    api_key: str = LLM_API_KEY,
    model: str = LLM_MODEL,
    model_path: str = LLM_MODEL_PATH,
    device: str = "auto",
    max_tokens: int = LLM_MAX_TOKENS,
    enable_thinking: bool = LLM_ENABLE_THINKING,
    load_in_4bit: bool = LLM_LOAD_IN_4BIT,
    device_map: str = LLM_DEVICE_MAP,
    timeout: float = 180.0,
):
    if provider == "echo":
        return EchoClient()
    if provider == "openai":
        return OpenAIChatClient(
            base_url=base_url, model=model, api_key=api_key, timeout=timeout
        )
    if provider == "local":
        return LocalChatClient(
            model_path=model_path or model,
            device=device,
            max_new_tokens=max_tokens,
            enable_thinking=enable_thinking,
            load_in_4bit=load_in_4bit,
            device_map=device_map,
        )
    raise LLMError(f"未知 LLM provider：{provider}")
