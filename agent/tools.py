from collections.abc import Callable
from pathlib import Path
from stat import S_ISDIR
from subprocess import TimeoutExpired, run
from sys import executable
from typing import Optional

from google.genai import types

MAX_FILE_CHARS = 10_000


class Workspace:
    """The model sees the bound methods' arguments, never the workspace root."""

    def __init__(self, root: Path):
        self.root = root.resolve(strict=True)
        self.tools: dict[str, Callable[..., str]] = {
            tool.__name__: tool
            for tool in (
                self.get_files_info,
                self.get_file_content,
                self.run_python_file,
                self.write_file,
            )
        }

    def declarations(self) -> types.Tool:
        return types.Tool(
            function_declarations=[
                types.FunctionDeclaration.from_callable_with_api_option(callable=tool)
                for tool in self.tools.values()
            ]
        )

    def call(self, call: types.FunctionCall, verbose: bool = False) -> types.Part:
        if not call.name:
            raise ValueError("Missing function name")
        tool = self.tools.get(call.name)
        try:
            if tool is None:
                raise ValueError(f"Unknown function: {call.name}")
            arguments = call.args or {}
            if arguments.get("args") is not None and not isinstance(
                arguments["args"], list
            ):
                raise TypeError("args must be a list")
            response = {"result": tool(**arguments)}
        except (OSError, ValueError, TypeError, TimeoutExpired) as error:
            response = {"error": str(error)}
        if verbose:
            print(f"{call.name}({call.args or {}}) -> {response}")
        return types.Part(
            function_response=types.FunctionResponse(
                id=call.id, name=call.name, response=response
            )
        )

    def _path(self, name: str) -> Path:
        path = (self.root / name).resolve()
        if Path(name).is_absolute() or not path.is_relative_to(self.root):
            raise ValueError(f'Cannot access "{name}" outside the working directory')
        return path

    def get_files_info(self, directory: Optional[str] = None) -> str:
        """List files and directories with sizes. Defaults to the working directory."""
        lines: list[str] = []
        for child in sorted(self._path(directory or ".").iterdir()):
            info = child.lstat()
            lines.append(
                f"- {child.name}: file_size={info.st_size} bytes, is_dir={S_ISDIR(info.st_mode)}\n"
            )
        return "".join(lines)

    def get_file_content(self, file_path: str) -> str:
        """Read a text file, reporting any truncation."""
        path = self._path(file_path)
        if not path.is_file():
            raise ValueError(f'Not a regular file: "{file_path}"')
        with path.open(encoding="utf-8") as file:
            text = file.read(MAX_FILE_CHARS + 1)
        if len(text) > MAX_FILE_CHARS:
            return (
                text[:MAX_FILE_CHARS]
                + f'[...File "{file_path}" truncated at {MAX_FILE_CHARS} characters]'
            )
        return text

    def run_python_file(self, file_path: str, args: Optional[list[str]] = None) -> str:
        """Run a Python file with optional command-line arguments."""
        path = self._path(file_path)
        if path.suffix != ".py" or not path.is_file():
            raise ValueError(f'Not a Python file: "{file_path}"')
        result = run(
            [executable, path, *(args or [])],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=30,
        )
        return f"Exit code: {result.returncode}\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"

    def write_file(self, file_path: str, content: str) -> str:
        """Create or overwrite a text file."""
        count = self._path(file_path).write_text(content, encoding="utf-8")
        return f'Successfully wrote to "{file_path}" ({count} characters written)'
