"""Entry point staged at the root of a verified native-host package."""

from pathlib import Path
import sys


if __name__ == "__main__":
    if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
        raise SystemExit(1)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from src.srdc.native_messaging import main
    raise SystemExit(main())
