"""Auto Engine tool package initialization."""

from app.tools.registry import tool_registry
from app.tools.catalog import register_foundational_tools

register_foundational_tools(tool_registry)
