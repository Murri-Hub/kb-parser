"""Allow ``python -m kb_parser`` as an alternative to the ``kb-parser`` command."""

from .cli import main

raise SystemExit(main())
