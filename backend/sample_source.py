# Sample file for testing the bug-fix pipeline.
# Bug: divide() does not handle division by zero.

def divide(a: float, b: float) -> float:
    return a / b  # Fails when b == 0

def multiply(a: float, b: float) -> float:
    return a * b
