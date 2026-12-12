import os
from pathlib import Path

from google import genai
from google.genai import types

from agent.tools import Workspace
from prompts import SYSTEM_PROMPT


def run_with_tools(
    client: genai.Client,
    prompt: str,
    root: Path,
    *,
    verbose: bool = False,
    max_iterations: int = 20,
) -> str:
    workspace = Workspace(root)
    chat = client.chats.create(
        model=os.getenv("GEMINI_MODEL") or "gemini-flash-latest",
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT, tools=[workspace.declarations()]
        ),
    )
    message: str | list[types.Part] = prompt
    for _ in range(max_iterations):
        response = chat.send_message(message)
        if verbose and (usage := response.usage_metadata):
            print(
                f"Prompt tokens: {usage.prompt_token_count}, response tokens: {usage.candidates_token_count}"
            )

        calls = response.function_calls
        if not calls:
            if not (text := response.text) or not text.strip():
                raise RuntimeError("Model returned no answer or tool calls")
            return text
        message = [workspace.call(call, verbose) for call in calls]

    raise RuntimeError(f"Reached the {max_iterations}-turn limit without an answer")
