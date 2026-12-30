# With OMA_PART=2/4, only every fourth test runs, from the second on. The four parts together are all of them.
import os


def pytest_collection_modifyitems(config, items):
    part = os.environ.get("OMA_PART", "")
    if part:
        k, n = map(int, part.split("/"))
        assert 1 <= k <= n, f"OMA_PART={part}"
        rest = [t for i, t in enumerate(items) if i % n != k - 1]
        items[:] = [t for i, t in enumerate(items) if i % n == k - 1]
        config.hook.pytest_deselected(items=rest)
