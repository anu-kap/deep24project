"""
Agent 3: Fixing Agent — when tests fail, calls Ollama to produce a patch and applies it.
"""
from pathlib import Path

from agents.ollama_client import complete


SYSTEM_PROMPT = """You are a senior software engineer fixing a bug. You will be given:
1. The bug description
2. The current SOURCE/MODULE code (the file that is being tested)
3. The failing test output

Your job: produce the FIXED SOURCE/MODULE only.

CRITICAL: Output ONLY the production code that lives in the module under test (e.g. the def add(...) and any helpers). Do NOT include:
- Any test functions (def test_...)
- import pytest
- Any test code at all

The tests are in a separate file; they import from this module. Your output is only this module's code—the code that defines the functions being tested. No markdown fences, no explanations. Valid Python that makes the tests pass."""


def fix_code(
    bug_description: str,
    source_code: str,
    test_failure_output: str,
) -> str:
    """Use Ollama to generate fixed source code. Returns new file content."""
    user_content = f"""Bug description:
{bug_description}

Current source code:
```python
{source_code}
```

Failing test output:
```
{test_failure_output}
```

Output ONLY the fixed module/source code (the code under test). No test functions, no pytest. No markdown, no explanation."""
    content = complete(user_content, system=SYSTEM_PROMPT, temperature=0.1)
    content = (content or "").strip()
    if content.startswith("```"):
        lines = content.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        content = "\n".join(lines)
    # Safeguard: if model still output test code, keep only the module part (before first def test_)
    if "def test_" in content:
        before = content.split("def test_")[0].rstrip()
        if before.strip():
            content = before
    return content


def apply_patch(file_path: str, new_content: str, workspace_root: str | None = None) -> None:
    """Write the patched content to the file. Uses workspace_root to resolve path if given."""
    path = Path(file_path)
    if workspace_root and not path.is_absolute():
        path = Path(workspace_root) / path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(new_content, encoding="utf-8")
