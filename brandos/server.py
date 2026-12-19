"""The MCP server's old name, kept so `python -m brandos.server`, `from brandos import server` and patching
`brandos.server.store` keep working (FR-P0-01, ADR-001). The server itself is brandos/adapters/mcp.py.

Importing this module replaces it in sys.modules with the adapter module, rather than copying its names, so a test
that patches `brandos.server.store` patches the store the tools really use.
"""
import sys

from .adapters import mcp as _adapter

if __name__ == "__main__":
    _adapter.main()
else:
    sys.modules[__name__] = _adapter
