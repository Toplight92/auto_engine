"""Tool implementation bootstrap for Auto Engine."""

from __future__ import annotations

from typing import Any

from app.tools.implementations.browser_automation import (
    register_browser_automation_implementation,
)
from app.tools.implementations.file_manager import (
    register_file_manager_implementations,
)
from app.tools.implementations.http_api import (
    register_http_api_implementation,
)
from app.tools.implementations.webhook import (
    register_webhook_implementation,
)
from app.tools.implementations.llm import (
    register_llm_implementation,
)
from app.tools.implementations.messaging import (
    register_messaging_implementation,
)
from app.tools.implementations.data_transformer import (
    register_data_transformer_implementation,
)
from app.tools.implementations.document_processor import (
    register_document_processor_implementation,
)
from app.tools.implementations.email import (
    register_email_implementation,
)
from app.tools.implementations.scheduler import (
    register_scheduler_implementation,
)
from app.tools.implementations.authentication import (
    register_authentication_implementation,
)
from app.tools.implementations.prompt_engineering import (
    register_prompt_engineering_implementation,
)
from app.tools.implementations.data_analysis import register_data_analysis_implementation
from app.tools.implementations.foundational import (
    register_foundational_implementations,
)


def register_all_implementations(executor: Any) -> None:
    """Register all available tool implementations with an executor."""

    register_http_api_implementation(executor)
    register_webhook_implementation(executor)
    register_llm_implementation(executor)
    register_messaging_implementation(executor)
    register_file_manager_implementations(executor)
    register_browser_automation_implementation(executor)
    register_data_transformer_implementation(executor)
    register_document_processor_implementation(executor)
    register_email_implementation(executor)
    register_scheduler_implementation(executor)
    register_authentication_implementation(executor)
    register_prompt_engineering_implementation(executor)
    register_foundational_implementations(executor)
    register_data_analysis_implementation(executor)

