import argparse
import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai.errors import APIError

from agent.run_with_tools import run_with_tools


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ask a coding agent about the sample calculator."
    )
    parser.add_argument("prompt")
    parser.add_argument(
        "--verbose", action="store_true", help="Show tool results and token counts"
    )
    args = parser.parse_args()
    if not args.prompt.strip():
        parser.error("Provide a non-empty prompt")
    load_dotenv()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        parser.error("Set GEMINI_API_KEY to run the agent")
    root = Path(__file__).resolve().parent / "calculator"
    try:
        with genai.Client(api_key=key) as client:
            print(run_with_tools(client, args.prompt, root, verbose=args.verbose))
    except (APIError, RuntimeError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
