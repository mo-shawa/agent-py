# Calculator coding agent

Run `uv run python -m unittest` for offline tests. They use scripted model replies and the real calculator.

To use Gemini, set `GEMINI_API_KEY` and run `uv run main.py "How does the calculator handle precedence?"`. Add `--verbose` to see tool results and token counts. Set `GEMINI_MODEL` to override `gemini-flash-latest`.

The agent can edit files and run Python in `calculator/`. Only run it in a disposable environment with trusted code. Executed Python has your user permissions, including access to the environment.
