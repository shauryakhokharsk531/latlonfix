"""Generate the seed-17 registry in a temporary directory and print `latlonfix summary`."""

from __future__ import annotations

import tempfile
from pathlib import Path

from latlonfix.cli import main
from latlonfix.generate import DEFAULT_SEED, generate_registry, write_registry


def run() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        paths = write_registry(generate_registry(DEFAULT_SEED), Path(tmp))
        return main(
            [
                "summary",
                str(paths["assets"]),
                "--territories",
                str(paths["territories"]),
                "--truth",
                str(paths["truth"]),
            ]
        )


if __name__ == "__main__":
    raise SystemExit(run())
