"""
FastAPI app: Bug analysis pipeline — loop: generate tests → run tests → fix → repeat until pass or max iterations.
"""
import logging
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
import json

from agents.test_generator import generate_tests
from agents.test_runner import run_tests
from agents.fixer import fix_code, apply_patch

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

app = FastAPI(title="Bug Fix Pipeline")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

WORKSPACE = Path(__file__).parent / "workspace"
WORKSPACE.mkdir(exist_ok=True)

MAX_ITERATIONS = 1  # Lowered for quicker runs; increase when pipeline is stable


@app.exception_handler(Exception)
def unhandled_exception(request, exc: Exception):
    """Ensure every failure returns JSON so the frontend never sees empty/invalid response."""
    log.exception("Unhandled exception")
    return JSONResponse(
        status_code=500,
        content={"detail": str(exc), "message": "Internal error: " + str(exc)},
    )


class AnalyzeRequest(BaseModel):
    file_path: str = "source.py"
    file_content: str | None = None
    repo_file_url: str | None = None
    bug_description: str
    max_iterations: int | None = None  # Override default MAX_ITERATIONS


class AnalyzeResponse(BaseModel):
    success: bool
    step: str
    iterations_used: int = 0
    generated_tests: str | None = None
    test_passed: bool | None = None
    test_stdout: str | None = None
    test_stderr: str | None = None
    test_error: str | None = None
    fix_applied: bool = False
    patched_content: str | None = None
    message: str


def _get_file_content(req: "AnalyzeRequest") -> str:
    if req.file_content:
        return req.file_content
    if req.repo_file_url:
        with httpx.Client(follow_redirects=True) as client:
            r = client.get(req.repo_file_url, timeout=15.0)
            r.raise_for_status()
            return r.text
    raise HTTPException(
        status_code=400,
        detail="Provide either file_content or repo_file_url",
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": "backend"}


@app.get("/api/health")
def api_health():
    return {"status": "ok", "service": "backend"}


@app.get("/api/hello")
def api_hello():
    return {"message": "Hello from backend!"}


@app.post("/api/analyze")
def analyze(req: AnalyzeRequest):
    """Run the bug-fix pipeline. Always returns JSON (200 with success=False or 500 with detail)."""
    try:
        return _analyze(req)
    except HTTPException:
        raise
    except Exception as e:
        log.exception("Analyze failed")
        return JSONResponse(
            status_code=500,
            content={"detail": str(e), "message": str(e)},
        )


def _response_to_dict(r: AnalyzeResponse) -> dict:
    return r.model_dump()


@app.post("/api/analyze/stream")
def analyze_stream(req: AnalyzeRequest):
    """Stream progress events as NDJSON, then final result. For live activity log."""
    def generate():
        try:
            for event in _analyze_stream(req):
                yield json.dumps(event) + "\n"
        except HTTPException as e:
            yield json.dumps({"type": "error", "detail": e.detail}) + "\n"
        except Exception as e:
            log.exception("Stream failed")
            yield json.dumps({"type": "error", "detail": str(e)}) + "\n"

    return StreamingResponse(
        generate(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


def _analyze_stream(req: AnalyzeRequest):
    """Generator: yield progress events, then {"type": "done", "result": ...}."""
    if not req.bug_description.strip():
        raise HTTPException(status_code=400, detail="bug_description is required")

    try:
        source_code = _get_file_content(req)
    except httpx.HTTPError as e:
        raise HTTPException(status_code=400, detail=f"Failed to fetch file: {e}")

    file_path = req.file_path or "source.py"
    base_name = Path(file_path).stem
    max_iters = req.max_iterations if req.max_iterations is not None else MAX_ITERATIONS

    yield {"type": "progress", "step": "start", "message": "Pipeline started.", "iteration": 0}

    current_source = source_code
    bug_description = req.bug_description
    last_tests = ""
    last_stdout = ""
    last_stderr = ""
    last_error: str | None = None
    patched_content: str | None = None
    fix_was_applied = False

    for iteration in range(1, max_iters + 1):
        yield {"type": "progress", "step": "generate_tests", "message": f"Iteration {iteration}/{max_iters}: Generating tests (Agent 1)...", "iteration": iteration}
        try:
            generated_tests = generate_tests(
                bug_description=bug_description,
                source_code=current_source,
                file_path=file_path,
            )
        except Exception as e:
            yield {"type": "done", "result": _response_to_dict(AnalyzeResponse(
                success=False,
                step="generate_tests",
                iterations_used=iteration,
                generated_tests=last_tests or None,
                test_passed=False,
                test_stdout=last_stdout or None,
                test_stderr=last_stderr or None,
                test_error=last_error,
                fix_applied=fix_was_applied,
                patched_content=patched_content,
                message=f"Iteration {iteration}: generate_tests failed: {e}",
            ))}
            return

        if not generated_tests:
            yield {"type": "done", "result": _response_to_dict(AnalyzeResponse(
                success=False,
                step="generate_tests",
                iterations_used=iteration,
                message=f"Iteration {iteration}: No tests generated.",
            ))}
            return

        last_tests = generated_tests
        yield {"type": "step_detail", "iteration": iteration, "step": "generate_tests", "title": "Agent 1: Generated tests", "content": generated_tests}
        yield {"type": "progress", "step": "run_tests", "message": f"Iteration {iteration}: Running tests (Agent 2)...", "iteration": iteration}

        result = run_tests(
            source_code=current_source,
            test_code=generated_tests,
            file_path=file_path,
            module_name=base_name,
        )
        last_stdout = result.stdout
        last_stderr = result.stderr
        last_error = result.error_message
        yield {"type": "step_detail", "iteration": iteration, "step": "run_tests", "title": "Agent 2: Test run", "content": result.stdout or "", "stderr": result.stderr or ""}

        if result.passed:
            try:
                apply_patch(file_path, current_source, workspace_root=str(WORKSPACE))
            except Exception:
                pass
            yield {"type": "done", "result": _response_to_dict(AnalyzeResponse(
                success=True,
                step="run_tests",
                iterations_used=iteration,
                generated_tests=generated_tests,
                test_passed=True,
                test_stdout=result.stdout,
                test_stderr=result.stderr,
                message=f"All tests passed after {iteration} iteration(s).",
            ))}
            return

        yield {"type": "progress", "step": "fix", "message": f"Iteration {iteration}: Fixing code (Agent 3)...", "iteration": iteration}
        try:
            patched_content = fix_code(
                bug_description=bug_description,
                source_code=current_source,
                test_failure_output=result.error_message or (result.stderr or result.stdout),
            )
        except Exception as e:
            yield {"type": "done", "result": _response_to_dict(AnalyzeResponse(
                success=False,
                step="fix",
                iterations_used=iteration,
                generated_tests=generated_tests,
                test_passed=False,
                test_stdout=result.stdout,
                test_stderr=result.stderr,
                test_error=result.error_message,
                fix_applied=False,
                patched_content=patched_content,
                message=f"Iteration {iteration}: fix step failed: {e}",
            ))}
            return

        fix_was_applied = True
        yield {"type": "step_detail", "iteration": iteration, "step": "fix", "title": "Agent 3: Patched code", "content": patched_content}
        yield {"type": "progress", "step": "re_run_tests", "message": f"Iteration {iteration}: Re-running tests after fix...", "iteration": iteration}

        re_run = run_tests(
            source_code=patched_content,
            test_code=generated_tests,
            file_path=file_path,
            module_name=base_name,
        )
        last_stdout = re_run.stdout
        last_stderr = re_run.stderr
        last_error = re_run.error_message
        yield {"type": "step_detail", "iteration": iteration, "step": "re_run_tests", "title": "Agent 2: Re-run after fix", "content": re_run.stdout or "", "stderr": re_run.stderr or ""}

        if re_run.passed:
            try:
                apply_patch(file_path, patched_content, workspace_root=str(WORKSPACE))
            except Exception:
                pass
            yield {"type": "done", "result": _response_to_dict(AnalyzeResponse(
                success=True,
                step="fix",
                iterations_used=iteration,
                generated_tests=generated_tests,
                test_passed=True,
                test_stdout=re_run.stdout,
                test_stderr=re_run.stderr,
                fix_applied=True,
                patched_content=patched_content,
                message=f"Fix applied and all tests passed after {iteration} iteration(s).",
            ))}
            return

        current_source = patched_content
        bug_description = (
            f"{req.bug_description}\n\n"
            f"Latest attempt still fails. Test failure output:\n{re_run.error_message or re_run.stderr or re_run.stdout}"
        )

    try:
        apply_patch(file_path, patched_content or current_source, workspace_root=str(WORKSPACE))
    except Exception:
        pass
    yield {"type": "done", "result": _response_to_dict(AnalyzeResponse(
        success=False,
        step="max_iterations",
        iterations_used=max_iters,
        generated_tests=last_tests or None,
        test_passed=False,
        test_stdout=last_stdout or None,
        test_stderr=last_stderr or None,
        test_error=last_error,
        fix_applied=fix_was_applied,
        patched_content=patched_content,
        message=f"Stopped after {max_iters} iterations; tests still failing.",
    ))}


def _analyze(req: AnalyzeRequest):
    if not req.bug_description.strip():
        raise HTTPException(status_code=400, detail="bug_description is required")

    try:
        source_code = _get_file_content(req)
    except httpx.HTTPError as e:
        raise HTTPException(status_code=400, detail=f"Failed to fetch file: {e}")

    file_path = req.file_path or "source.py"
    base_name = Path(file_path).stem
    max_iters = req.max_iterations if req.max_iterations is not None else MAX_ITERATIONS

    current_source = source_code
    bug_description = req.bug_description
    last_tests = ""
    last_stdout = ""
    last_stderr = ""
    last_error: str | None = None
    patched_content: str | None = None
    fix_was_applied = False

    for iteration in range(1, max_iters + 1):
        # --- Agent 1: Generate tests ---
        try:
            generated_tests = generate_tests(
                bug_description=bug_description,
                source_code=current_source,
                file_path=file_path,
            )
        except Exception as e:
            return AnalyzeResponse(
                success=False,
                step="generate_tests",
                iterations_used=iteration,
                generated_tests=last_tests or None,
                test_passed=False,
                test_stdout=last_stdout or None,
                test_stderr=last_stderr or None,
                test_error=last_error,
                fix_applied=fix_was_applied,
                patched_content=patched_content,
                message=f"Iteration {iteration}: generate_tests failed: {e}",
            )

        if not generated_tests:
            return AnalyzeResponse(
                success=False,
                step="generate_tests",
                iterations_used=iteration,
                message=f"Iteration {iteration}: No tests generated.",
            )

        last_tests = generated_tests

        # --- Agent 2: Run tests ---
        result = run_tests(
            source_code=current_source,
            test_code=generated_tests,
            file_path=file_path,
            module_name=base_name,
        )
        last_stdout = result.stdout
        last_stderr = result.stderr
        last_error = result.error_message

        if result.passed:
            try:
                apply_patch(file_path, current_source, workspace_root=str(WORKSPACE))
            except Exception:
                pass
            return AnalyzeResponse(
                success=True,
                step="run_tests",
                iterations_used=iteration,
                generated_tests=generated_tests,
                test_passed=True,
                test_stdout=result.stdout,
                test_stderr=result.stderr,
                message=f"All tests passed after {iteration} iteration(s).",
            )

        # --- Agent 3: Fix ---
        try:
            patched_content = fix_code(
                bug_description=bug_description,
                source_code=current_source,
                test_failure_output=result.error_message or (result.stderr or result.stdout),
            )
        except Exception as e:
            return AnalyzeResponse(
                success=False,
                step="fix",
                iterations_used=iteration,
                generated_tests=generated_tests,
                test_passed=False,
                test_stdout=result.stdout,
                test_stderr=result.stderr,
                test_error=result.error_message,
                fix_applied=False,
                patched_content=patched_content,
                message=f"Iteration {iteration}: fix step failed: {e}",
            )

        fix_was_applied = True

        # Re-run tests on patched code
        re_run = run_tests(
            source_code=patched_content,
            test_code=generated_tests,
            file_path=file_path,
            module_name=base_name,
        )
        last_stdout = re_run.stdout
        last_stderr = re_run.stderr
        last_error = re_run.error_message

        if re_run.passed:
            try:
                apply_patch(file_path, patched_content, workspace_root=str(WORKSPACE))
            except Exception:
                pass
            return AnalyzeResponse(
                success=True,
                step="fix",
                iterations_used=iteration,
                generated_tests=generated_tests,
                test_passed=True,
                test_stdout=re_run.stdout,
                test_stderr=re_run.stderr,
                fix_applied=True,
                patched_content=patched_content,
                message=f"Fix applied and all tests passed after {iteration} iteration(s).",
            )

        # Fix didn’t work: loop resets with new bug (patched code + failure as context)
        current_source = patched_content
        bug_description = (
            f"{req.bug_description}\n\n"
            f"Latest attempt still fails. Test failure output:\n{re_run.error_message or re_run.stderr or re_run.stdout}"
        )

    # Max iterations reached without success
    try:
        apply_patch(file_path, patched_content or current_source, workspace_root=str(WORKSPACE))
    except Exception:
        pass
    return AnalyzeResponse(
        success=False,
        step="max_iterations",
        iterations_used=max_iters,
        generated_tests=last_tests or None,
        test_passed=False,
        test_stdout=last_stdout or None,
        test_stderr=last_stderr or None,
        test_error=last_error,
        fix_applied=fix_was_applied,
        patched_content=patched_content,
        message=f"Stopped after {max_iters} iterations; tests still failing.",
    )
