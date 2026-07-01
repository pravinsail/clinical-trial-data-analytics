"""
Provider abstraction — swappable LLM backends for the governed chat.

Each provider:
  1. Receives the same governance harness (system_prompt + tool schemas + tool_registry)
  2. Runs its own agentic loop (Anthropic tool_use vs OpenAI function_calling protocols)
  3. Returns the same (text, tool_calls_made, stop_reason) tuple

Selected via AI_PROVIDER env var: "anthropic" | "openai" | "kimi"
"""
import json
import os
from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, List, Optional, Tuple


ToolRegistry = Dict[str, Callable[..., Any]]


def _anthropic_to_openai_tools(tools: List[Dict]) -> List[Dict]:
    """Convert Anthropic input_schema format → OpenAI parameters format."""
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t.get("input_schema", {"type": "object", "properties": {}}),
            },
        }
        for t in tools
    ]


# ── Base class ────────────────────────────────────────────────────────────────

class BaseLLMProvider(ABC):
    """
    Abstract provider. Subclasses implement the agentic loop for their protocol.
    """

    @abstractmethod
    def complete(
        self,
        system_prompt: str,
        messages: List[Dict],
        tools: List[Dict],
        tool_registry: ToolRegistry,
    ) -> Tuple[str, List[Dict], str]:
        """
        Run the agentic tool-use loop until the model produces a final text answer.

        Returns:
            text           — final assistant response
            tool_calls     — list of {tool, input} dicts (audit trail)
            stop_reason    — final stop/finish reason string
        """


# ── Anthropic (Claude) ────────────────────────────────────────────────────────

class AnthropicProvider(BaseLLMProvider):
    """Uses the Anthropic SDK with tool_use protocol."""

    def __init__(self, api_key: str, model: str = "claude-sonnet-4-6"):
        import anthropic
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model
        self.provider_name = "anthropic"

    def complete(self, system_prompt, messages, tools, tool_registry):
        tool_calls_made: List[Dict] = []
        current_messages = list(messages)

        response = self.client.messages.create(
            model=self.model,
            max_tokens=2048,
            system=system_prompt,
            tools=tools,
            messages=current_messages,
        )

        while response.stop_reason == "tool_use":
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    fn = tool_registry.get(block.name)
                    try:
                        result = fn(**block.input) if fn else {"error": f"Unknown tool: {block.name}"}
                    except Exception as exc:
                        result = {"error": str(exc), "tool": block.name}

                    tool_calls_made.append({"tool": block.name, "input": dict(block.input), "_result": result})
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(result, default=str),
                    })

            current_messages = current_messages + [
                {"role": "assistant", "content": response.content},
                {"role": "user", "content": tool_results},
            ]
            response = self.client.messages.create(
                model=self.model,
                max_tokens=2048,
                system=system_prompt,
                tools=tools,
                messages=current_messages,
            )

        text = "".join(b.text for b in response.content if hasattr(b, "text"))
        return text, tool_calls_made, response.stop_reason


# ── OpenAI ────────────────────────────────────────────────────────────────────

class OpenAIProvider(BaseLLMProvider):
    """Uses the OpenAI SDK with function_calling protocol."""

    def __init__(self, api_key: str, model: str = "gpt-4o", base_url: str = None):
        from openai import OpenAI
        kwargs: Dict[str, Any] = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self.client = OpenAI(**kwargs)
        self.model = model
        self.provider_name = "openai"

    def complete(self, system_prompt, messages, tools, tool_registry):
        tool_calls_made: List[Dict] = []
        oai_tools = _anthropic_to_openai_tools(tools)

        # OpenAI takes the system prompt as the first message
        current_messages: List[Dict] = [
            {"role": "system", "content": system_prompt}
        ] + list(messages)

        response = self.client.chat.completions.create(
            model=self.model,
            messages=current_messages,
            tools=oai_tools,
            tool_choice="auto",
        )

        while response.choices[0].finish_reason == "tool_calls":
            assistant_msg = response.choices[0].message
            # Append the assistant message (contains tool_calls)
            current_messages.append(assistant_msg)

            for tc in assistant_msg.tool_calls:
                args = json.loads(tc.function.arguments)
                fn = tool_registry.get(tc.function.name)
                try:
                    result = fn(**args) if fn else {"error": f"Unknown tool: {tc.function.name}"}
                except Exception as exc:
                    result = {"error": str(exc), "tool": tc.function.name}

                tool_calls_made.append({"tool": tc.function.name, "input": args, "_result": result})
                current_messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(result, default=str),
                })

            response = self.client.chat.completions.create(
                model=self.model,
                messages=current_messages,
                tools=oai_tools,
                tool_choice="auto",
            )

        text = response.choices[0].message.content or ""
        return text, tool_calls_made, response.choices[0].finish_reason


# ── Kimi (Moonshot AI) — OpenAI-compatible ───────────────────────────────────

class KimiProvider(OpenAIProvider):
    """
    Kimi (Moonshot AI) uses an OpenAI-compatible API.
    Base URL: https://api.moonshot.cn/v1
    Models: moonshot-v1-8k, moonshot-v1-32k, moonshot-v1-128k
    """

    KIMI_BASE_URL = "https://api.moonshot.cn/v1"

    def __init__(self, api_key: str, model: str = "moonshot-v1-8k"):
        super().__init__(api_key=api_key, model=model, base_url=self.KIMI_BASE_URL)
        self.provider_name = "kimi"


# ── Factory ───────────────────────────────────────────────────────────────────

PROVIDER_INFO = {
    "anthropic": {
        "key_env": "ANTHROPIC_API_KEY",
        "default_model": "claude-sonnet-4-6",
        "protocol": "tool_use",
    },
    "openai": {
        "key_env": "OPENAI_API_KEY",
        "default_model": "gpt-4o",
        "protocol": "function_calling",
    },
    "kimi": {
        "key_env": "KIMI_API_KEY",
        "default_model": "moonshot-v1-8k",
        "protocol": "openai-compatible (function_calling)",
        "base_url": "https://api.moonshot.cn/v1",
    },
}


def get_provider(
    provider_name: Optional[str] = None,
    api_key: Optional[str] = None,
    model: Optional[str] = None,
) -> BaseLLMProvider:
    """
    Instantiate the correct provider.

    Explicit parameters take priority over environment variables,
    enabling the UI to supply credentials without requiring env vars to be set.

    Priority order for each value:
        explicit param → env var → built-in default

    Env vars (fallback when param not supplied):
        AI_PROVIDER         — "anthropic" | "openai" | "kimi"  (default: anthropic)
        ANTHROPIC_API_KEY / OPENAI_API_KEY / KIMI_API_KEY
        AI_MODEL            — optional model override
    """
    name = (
        provider_name
        or os.environ.get("AI_PROVIDER", "anthropic")
    ).lower().strip()

    info = PROVIDER_INFO.get(name)
    if not info:
        raise ValueError(
            f"Unknown provider '{name}'. Choose from: {', '.join(PROVIDER_INFO)}"
        )

    key = api_key or os.environ.get(info["key_env"], "")
    if not key:
        raise ValueError(
            f"Provider '{name}' requires an API key. "
            f"Enter it in the dashboard settings panel or set {info['key_env']}."
        )

    final_model = model or os.environ.get("AI_MODEL", "") or info["default_model"]

    if name == "anthropic":
        return AnthropicProvider(api_key=key, model=final_model)
    elif name == "openai":
        return OpenAIProvider(api_key=key, model=final_model)
    elif name == "kimi":
        return KimiProvider(api_key=key, model=final_model)

    raise ValueError(f"Provider '{name}' not implemented.")


def active_provider_info() -> Dict[str, str]:
    """Returns metadata about the currently configured provider (no secrets)."""
    name = os.environ.get("AI_PROVIDER", "anthropic").lower().strip()
    info = PROVIDER_INFO.get(name, {})
    return {
        "provider": name,
        "model": os.environ.get("AI_MODEL", "") or info.get("default_model", ""),
        "protocol": info.get("protocol", ""),
        "base_url": info.get("base_url", ""),
    }
