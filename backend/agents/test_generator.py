"""
Agent 1: Test Generator — uses Ollama HTTP API to generate pytest tests from bug description.
"""
from agents.ollama_client import complete


SYSTEM_PROMPT = """You are a senior software engineer writing comprehensive unit tests.
Given a bug description and the relevant source code, generate a single pytest test file.

Rules:
1. Be CONSISTENT: pick one contract for invalid inputs (None, wrong types). Either the function raises (e.g. TypeError) or it returns a value. Do NOT mix: e.g. do not have both "assert add(None, 0) == None" and "pytest.raises(TypeError)" for the same kind of input. Prefer using pytest.raises(TypeError) for invalid/None/non-numeric inputs, and only assert return values for valid inputs.
2. Include: common cases (valid inputs), edge cases (zero, negatives, large numbers), and invalid-input cases (use pytest.raises for TypeErrors).
3. Assume the code under test is importable from a module named "target_module" (this string will be replaced with the real module name). Use: "from target_module import ..." at the top.
4. Output ONLY the test file: import pytest, import from target_module, then def test_...(): functions. No explanations, no markdown fences."""


def generate_tests(bug_description: str, source_code: str, file_path: str = "source.py") -> str:
    """Generate pytest tests from bug description and source. Returns test file content."""
    user_content = f"""Bug description:
{bug_description}

Source code (file: {file_path}):
```python
{source_code}
```

Generate a complete pytest test file that covers this bug and related edge cases. Output only the test file content, no markdown fences."""
    content = complete(user_content, system=SYSTEM_PROMPT, temperature=0.2)
    content = (content or "").strip()
    if content.startswith("```"):
        lines = content.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        content = "\n".join(lines)
    return content
