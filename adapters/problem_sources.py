"""Open the mathematics competition source index on request."""

import importlib.util
from functools import lru_cache
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def source_reader():
    script = ROOT / "skills" / "mathematics_competition" / "scripts" / "scrape_cmathc.py"
    spec = importlib.util.spec_from_file_location("scrape_cmathc", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def open_source_index(log=print):
    module = source_reader()
    module.collect(log=log)
    return module.CACHE / "source_index.html"
