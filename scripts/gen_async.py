#!/usr/bin/env python3
"""Writes src/ghala/aresources.py from src/ghala/resources.py.

    python3 scripts/gen_async.py          # rewrite the file
    python3 scripts/gen_async.py --check  # exit 1 when the file is out of date (CI runs this)

The sync resources are the one place the methods are written. A method that calls the client becomes `async def`
and awaits it; `each` stays a plain method that returns an async iterator.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "ghala" / "resources.py"
OUT = ROOT / "src" / "ghala" / "aresources.py"

HEADER = '"""The async resources. Generated from resources.py by scripts/gen_async.py: do not edit by hand."""\n'


def transform(text: str) -> str:
    text = re.sub(r'^""".*?"""\n', HEADER, text, count=1, flags=re.S)
    text = text.replace("from typing import Any, Dict, Iterator,", "from typing import Any, AsyncIterator, Dict,")
    text = text.replace("from .pagination import Page", "from .pagination import AsyncPage")
    text = text.replace("Iterator[", "AsyncIterator[")
    text = re.sub(r"\bPage\[", "AsyncPage[", text)

    parts = re.split(r"(?m)^(    def )", text)
    out = [parts[0]]
    for marker, body in zip(parts[1::2], parts[2::2]):
        if "self._c.run(" in body or "self._c.page(" in body:
            marker = "    async def "
            body = body.replace("return self._c.run(", "return await self._c.run(")
            body = body.replace("return self._c.page(", "return await self._c.page(")
        out.append(marker + body)
    return "".join(out)


def main() -> int:
    fresh = transform(SRC.read_text())
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != fresh:
            print("src/ghala/aresources.py is out of date. Run: python3 scripts/gen_async.py", file=sys.stderr)
            return 1
        print("aresources.py is current.")
        return 0
    OUT.write_text(fresh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
