"""Multi-provider AI client (Gemini, OpenAI, Anthropic, and deterministic mock fallback)."""

from dataclasses import dataclass

from app.core.config import settings


@dataclass
class AICompletion:
    content: str
    provider: str
    model: str


class AIProviderClient:
    """Thin abstraction over LLM providers so Dart can swap providers via env config."""

    def __init__(self) -> None:
        self.provider = settings.ai_provider.lower().strip()
        self.model = settings.ai_model.strip()

    def _effective_provider(self) -> str:
        if self.provider == "gemini" and settings.gemini_api_key:
            return "gemini"
        if self.provider == "openai" and settings.openai_api_key:
            return "openai"
        if self.provider == "anthropic" and settings.anthropic_api_key:
            return "anthropic"
        return "mock"

    async def complete(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
    ) -> AICompletion:
        provider = self._effective_provider()

        if provider == "gemini":
            return await self._complete_gemini(system_prompt, messages)
        if provider == "openai":
            return await self._complete_openai(system_prompt, messages)
        if provider == "anthropic":
            return await self._complete_anthropic(system_prompt, messages)
        return self._complete_mock(system_prompt, messages)

    async def _complete_gemini(
        self, system_prompt: str, messages: list[dict[str, str]]
    ) -> AICompletion:
        from google import genai

        model_name = self.model or "gemini-2.5-flash"
        client = genai.Client(api_key=settings.gemini_api_key)
        prompt_text = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages)
        response = client.models.generate_content(
            model=model_name,
            contents=f"{system_prompt}\n\n{prompt_text}",
        )
        return AICompletion(
            content=response.text or "",
            provider="gemini",
            model=model_name,
        )

    async def _complete_openai(
        self, system_prompt: str, messages: list[dict[str, str]]
    ) -> AICompletion:
        from openai import AsyncOpenAI

        model_name = self.model or "gpt-4o-mini"
        client = AsyncOpenAI(api_key=settings.openai_api_key)
        chat_messages = [{"role": "system", "content": system_prompt}, *messages]
        response = await client.chat.completions.create(
            model=model_name,
            messages=chat_messages,
        )
        content = response.choices[0].message.content or ""
        return AICompletion(content=content, provider="openai", model=model_name)

    async def _complete_anthropic(
        self, system_prompt: str, messages: list[dict[str, str]]
    ) -> AICompletion:
        from anthropic import AsyncAnthropic

        model_name = self.model or "claude-3-5-sonnet-latest"
        client = AsyncAnthropic(api_key=settings.anthropic_api_key)
        response = await client.messages.create(
            model=model_name,
            max_tokens=1500,
            system=system_prompt,
            messages=messages,
        )
        text = "".join(block.text for block in response.content if hasattr(block, "text"))
        return AICompletion(content=text, provider="anthropic", model=model_name)

    def _complete_mock(
        self, system_prompt: str, messages: list[dict[str, str]]
    ) -> AICompletion:
        last_user = next(
            (m["content"] for m in reversed(messages) if m["role"] == "user"),
            "Hello",
        )
        preview = last_user.strip().replace("\n", " ")[:180]
        reply = (
            f"[Dart AI mock mode] Received your request: \"{preview}\".\n"
            "Configure AI_PROVIDER (gemini, openai, or anthropic) and the matching API key "
            "in .env to enable live responses with your connected Google Workspace and MCP tools."
        )
        return AICompletion(content=reply, provider="mock", model="dart-mock-v1")


ai_client = AIProviderClient()
