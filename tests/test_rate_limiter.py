import time

from llm import RateLimiter


def test_requests_are_spaced_by_the_rate_limit():
    key = "test-endpoint"
    RateLimiter._next_slot.pop(key, None)
    start = time.monotonic()
    for _ in range(3):
        RateLimiter.wait(key, rpm=600)  # 0.1 s apart
    assert time.monotonic() - start >= 0.19


def test_no_limit_means_no_wait():
    start = time.monotonic()
    for _ in range(5):
        RateLimiter.wait("unlimited", rpm=None)
    assert time.monotonic() - start < 0.05
