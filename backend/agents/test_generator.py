"""
Agent 1: Test Generator — uses Ollama HTTP API to generate pytest tests from bug description.
"""
from agents.ollama_client import complete


SYSTEM_PROMPT = """You are a senior software engineer writing unit tests for code that WILL BE FIXED. Write tests that assert the CORRECT (fixed) behavior so they pass after the fix.

Critical rules:
1. Write tests for the FIXED behavior, not the buggy behavior. Example: if the bug is "divide by zero", the fix will make the function raise ValueError when divisor is 0. So your test MUST use pytest.raises(ValueError) when calling with divisor zero (e.g. divide(5, 0)), not a bare call. Otherwise the test fails when the fixed code correctly raises.
2. For "division by zero" / "divide by zero": always use "with pytest.raises(ValueError):" and then call the function with the zero divisor. Same for any edge case where the fix is to raise an exception.
3. For invalid types (None, wrong types): use pytest.raises(TypeError). For invalid values that should raise (e.g. zero divisor): use pytest.raises(ValueError). Do not mix: do not call a function that will raise and then assert a return value.
4. Valid inputs only: use assert for return values. Invalid/edge inputs that should raise: use pytest.raises(ExpectedException).
5. Assume the code under test is importable from a module named "target_module" (replaced with the real name). Use "from target_module import ..." at the top.
6. Output ONLY the test file: import pytest, import from target_module, def test_...():. No explanations, no markdown fences."""


def generate_tests(bug_description: str, source_code: str, file_path: str = "source.py") -> str:
    """Generate pytest tests from bug description and source. Returns test file content."""
    user_content = f"""Bug description:
{bug_description}

Source code (file: {file_path}):
```python
{source_code}
```

Generate a complete pytest test file that covers this bug and related edge cases. Tests must expect the FIXED behavior: use pytest.raises(ValueError) for divide-by-zero or similar cases that will raise, and pytest.raises(TypeError) for invalid types. Do not write bare calls that would raise (e.g. divide(5, 0) with no raises)—the test would then fail on the fixed code. Output only the test file content, no markdown fences."""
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
