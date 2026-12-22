"""The catalogs for the frontend's mock: `python -m app.words.export`.

The mock stands in for the server and has no server to word its sentences, so it reads
them from `frontend/mock/words.json`, which this writes. A test holds the file to what
this would write.
"""

import dataclasses
import json
from pathlib import Path

from app.words.catalog import Catalogs
from app.words.wording import own_catalogs

MOCK_WORDS = Path(__file__).resolve().parents[3] / "frontend" / "mock" / "words.json"


def exported(catalogs: Catalogs) -> str:
    """The entries as the mock reads them: a JSON list of `en`, `pt` and `es`."""
    entries = [dataclasses.asdict(one) for one in catalogs.entries]
    return json.dumps(entries, indent=2, ensure_ascii=False) + "\n"


def main() -> None:
    catalogs = own_catalogs()
    MOCK_WORDS.write_text(exported(catalogs), encoding="utf-8")
    print(f"{len(catalogs.entries)} entries written to frontend/mock/words.json")


if __name__ == "__main__":
    main()
