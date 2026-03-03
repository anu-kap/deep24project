"""
Agent 2: Testing Agent — runs generated tests and reports pass/fail and errors.
"""
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class TestResult:
    passed: bool
    stdout: str
    stderr: str
    return_code: int
    error_message: str | None = None


def run_tests(
    source_code: str,
    test_code: str,
    file_path: str = "source.py",
    module_name: str = "target_module",
) -> TestResult:
    """
    Write source and tests to a temp dir, run pytest, return result.
    Replaces 'target_module' in test_code with the actual module name (filename without .py).
    """
    with tempfile.TemporaryDirectory(prefix="bugfix_") as tmpdir:
        root = Path(tmpdir)
        # Determine module name from file_path (e.g. "src/foo.py" -> we create src/foo.py and import as foo or src.foo)
        # For simplicity we put source in a single file and tests in test_*.py; we need the module on path.
        base_name = Path(file_path).stem
        # Place source file so it's importable
        source_file = root / f"{base_name}.py"
        source_file.write_text(source_code, encoding="utf-8")

        # Tests: replace target_module with base_name so "from target_module import X" -> "from base_name import X"
        test_code_fixed = test_code.replace("target_module", base_name)
        test_file = root / "test_generated.py"
        test_file.write_text(test_code_fixed, encoding="utf-8")

        env = os.environ.copy()
        env["PYTHONPATH"] = str(root)

        try:
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", str(test_file), "-v", "--tb=short"],
                capture_output=True,
                text=True,
                timeout=60,
                cwd=tmpdir,
                env=env,
            )
            stderr = proc.stderr or ""
            stdout = proc.stdout or ""
            passed = proc.returncode == 0
            error_message = None if passed else (stderr or stdout or "Tests failed.")
            return TestResult(
                passed=passed,
                stdout=stdout,
                stderr=stderr,
                return_code=proc.returncode,
                error_message=error_message,
            )
        except subprocess.TimeoutExpired:
            return TestResult(
                passed=False,
                stdout="",
                stderr="",
                return_code=-1,
                error_message="Test run timed out.",
            )
        except FileNotFoundError:
            return TestResult(
                passed=False,
                stdout="",
                stderr="",
                return_code=-1,
                error_message="pytest not found. Install pytest.",
            )
