# server/services/llm_client.py
import json
from pathlib import Path
import httpx

from server.core import config


class RequirementsLLMError(Exception):
    """Raised when the LLM fails to return valid JSON."""
    pass


class RequirementsLLM:
    """
    Client wrapper for any OpenAI-compatible chat-completions endpoint.
    This is the standardized backend LLM interface for the Workbench.
    """

    def __init__(self, api_url: str | None = None):
        self.api_url = api_url or config.LLM_API_BASE
        if not self.api_url:
            raise RequirementsLLMError(
                "LLM_API_BASE is not configured. Point it at any OpenAI-compatible "
                "endpoint (OpenWebUI, Ollama, OpenAI, ...) to enable AI drafting."
            )

        # Ensure prompt template exists
        self.template_path = Path("prompts/00_requirements_brief.md")
        if not self.template_path.exists():
            raise FileNotFoundError(
                "Missing prompt template: prompts/00_requirements_brief.md"
            )

        # Load system-level instructions for the LLM
        self.system_prompt = self.template_path.read_text()

    async def generate_brief(self, project_name: str, user_prompt: str) -> dict:
        """
        Sends the system prompt + user prompt to OpenWebUI,
        expects STRICT JSON as return value.
        """

        system_prompt = self.system_prompt.replace(
            "<<<PROJECT_NAME>>>", project_name
        )

        payload = {
            "model": config.LLM_MODEL,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
        }

        headers = {}
        if config.LLM_API_KEY:
            headers["Authorization"] = f"Bearer {config.LLM_API_KEY}"

        async with httpx.AsyncClient(timeout=90) as client:
            r = await client.post(
                f"{self.api_url}{config.LLM_CHAT_PATH}",
                json=payload,
                headers=headers,
            )

        if r.status_code != 200:
            raise RequirementsLLMError(
                f"LLM backend error {r.status_code}: {r.text}"
            )

        try:
            message = r.json()["choices"][0]["message"]["content"]
        except Exception as e:
            raise RequirementsLLMError(
                f"Malformed LLM response: {e}\nRaw: {r.text}"
            )

        # Parse strict JSON
        try:
            result = json.loads(message)
        except json.JSONDecodeError as e:
            raise RequirementsLLMError(
                f"LLM output is not valid JSON: {e}\nOutput:\n{message}"
            )

        return result
