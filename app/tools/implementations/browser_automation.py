"""Controlled Chromium/CDP browser-automation implementation for Auto Engine."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import tempfile
import time
from typing import Any, Dict
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import websocket

from app.tools.implementations.http_api import _validate_destination


SUPPORTED_ACTIONS = {
    "status",
    "open",
    "click",
    "type",
    "extract",
    "screenshot",
}

CHROMIUM_COMMAND = os.getenv("AUTO_ENGINE_CHROMIUM", "chromium-browser")
CDP_HOST = "127.0.0.1"
CDP_PORT = int(os.getenv("AUTO_ENGINE_CDP_PORT", "9222"))

if not 1024 <= CDP_PORT <= 65535:
    raise ValueError(
        "AUTO_ENGINE_CDP_PORT must be between 1024 and 65535."
    )
CDP_URL = f"http://{CDP_HOST}:{CDP_PORT}"

_browser_process: subprocess.Popen[Any] | None = None
_browser_ws: Any = None
_message_id = 0
_user_data_dir: str | None = None


def _validate_url(url: str) -> None:
    """Allow only HTTP(S) browser destinations outside blocked networks."""
    parsed = urlparse(url.strip())

    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Only HTTP and HTTPS URLs are supported.")

    _validate_destination(url)

def _cdp_version() -> Dict[str, Any] | None:
    """Return Chromium CDP version information when available."""
    try:
        with urlopen(
            Request(f"{CDP_URL}/json/version"),
            timeout=2,
        ) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception:
        return None


def _cdp_targets() -> list[Dict[str, Any]]:
    """Return currently available Chromium CDP targets."""
    with urlopen(
        Request(f"{CDP_URL}/json/list"),
        timeout=2,
    ) as response:
        return json.loads(response.read().decode("utf-8"))


def _start_chromium() -> None:
    """Start a dedicated headless Chromium instance if necessary."""
    global _browser_process, _user_data_dir

    version = _cdp_version()

    if version is not None:
        return

    _user_data_dir = tempfile.mkdtemp(prefix="auto_engine_chromium_")

    command = [
        CHROMIUM_COMMAND,
        "--headless",
        "--disable-gpu",
        "--disable-dev-shm-usage",
        f"--remote-debugging-address={CDP_HOST}",
        f"--remote-debugging-port={CDP_PORT}",
        f"--remote-allow-origins=http://{CDP_HOST}:{CDP_PORT}",
        f"--user-data-dir={_user_data_dir}",
        "about:blank",
    ]

    _browser_process = subprocess.Popen(
        command,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    deadline = time.time() + 10

    while time.time() < deadline:
        if _cdp_version() is not None:
            return

        if _browser_process.poll() is not None:
            raise RuntimeError("Chromium exited before the CDP backend became available.")

        time.sleep(0.25)

    raise RuntimeError("Timed out waiting for Chromium CDP backend.")


def _target_websocket_url() -> str:
    """Return a websocket URL for a usable page target."""
    targets = _cdp_targets()

    for target in targets:
        if (
            target.get("type") == "page"
            and target.get("webSocketDebuggerUrl")
        ):
            return target["webSocketDebuggerUrl"]

    raise RuntimeError("No Chromium page target is available.")


def _connect() -> Any:
    """Connect to the active Chromium page through CDP."""
    global _browser_ws

    _start_chromium()

    if _browser_ws is not None:
        try:
            if _browser_ws.connected:
                return _browser_ws
        except Exception:
            pass

    ws_url = _target_websocket_url()

    parsed_ws = urlparse(ws_url)

    if parsed_ws.scheme not in {"ws", "wss"}:
        raise RuntimeError(
            "Chromium returned an invalid CDP websocket URL."
        )

    if parsed_ws.hostname != CDP_HOST:
        raise RuntimeError(
            "Chromium CDP websocket target is not local."
        )

    if parsed_ws.port not in {None, CDP_PORT}:
        raise RuntimeError(
            "Chromium CDP websocket target uses an unexpected port."
        )

    _browser_ws = websocket.create_connection(
        ws_url,
        timeout=10,
    )

    return _browser_ws


def _command(method: str, params: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Send one CDP command and wait for its matching response."""
    global _message_id

    ws = _connect()

    _message_id += 1
    current_id = _message_id

    ws.send(
        json.dumps(
            {
                "id": current_id,
                "method": method,
                "params": params or {},
            }
        )
    )

    deadline = time.time() + 10

    while time.time() < deadline:
        remaining = max(0.1, deadline - time.time())

        try:
            ws.settimeout(remaining)
            message = json.loads(ws.recv())
        except websocket.WebSocketTimeoutException as exc:
            raise RuntimeError(
                f"Timed out waiting for CDP command: {method}"
            ) from exc

        # CDP can send asynchronous events on the same connection.
        # Ignore events until the response matching our command ID arrives.
        if message.get("id") != current_id:
            continue

        if "error" in message:
            raise RuntimeError(
                f"CDP error: {message['error']}"
            )

        return message.get("result", {})

    raise RuntimeError(f"Timed out waiting for CDP command: {method}")


def _evaluate(expression: str) -> Any:
    """Evaluate a controlled browser expression and return its value."""
    result = _command(
        "Runtime.evaluate",
        {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": True,
        },
    )

    exception = result.get("exceptionDetails")
    if exception:
        raise RuntimeError("Browser JavaScript evaluation failed.")

    remote_object = result.get("result", {})
    return remote_object.get("value")


def _escape_js(value: str) -> str:
    """Safely encode a Python string as a JavaScript string literal."""
    return json.dumps(value)


def _open(url: str) -> Dict[str, Any]:
    """Navigate the active browser page."""
    _validate_url(url)

    result = _command(
        "Page.navigate",
        {"url": url},
    )

    if result.get("errorText"):
        raise RuntimeError(result["errorText"])

    return {
        "success": True,
        "action": "open",
        "url": url,
    }


def _click(selector: str) -> Dict[str, Any]:
    """Click an element identified by a CSS selector."""
    selector_js = _escape_js(selector)

    expression = f"""
(() => {{
    const element = document.querySelector({selector_js});
    if (!element) return false;
    element.click();
    return true;
}})()
"""

    clicked = _evaluate(expression)

    if not clicked:
        raise ValueError(f"Element not found: {selector}")

    return {
        "success": True,
        "action": "click",
        "selector": selector,
    }


def _type(selector: str, text: str) -> Dict[str, Any]:
    """Type text into an input-like element."""
    selector_js = _escape_js(selector)
    text_js = _escape_js(text)

    expression = f"""
(() => {{
    const element = document.querySelector({selector_js});
    if (!element) return false;

    element.focus();

    if ("value" in element) {{
        element.value = {text_js};
    }} else {{
        element.textContent = {text_js};
    }}

    element.dispatchEvent(
        new Event("input", {{ bubbles: true }})
    );

    element.dispatchEvent(
        new Event("change", {{ bubbles: true }})
    );

    return true;
}})()
"""

    typed = _evaluate(expression)

    if not typed:
        raise ValueError(f"Element not found: {selector}")

    return {
        "success": True,
        "action": "type",
        "selector": selector,
        "text_length": len(text),
    }


def _extract(selector: str) -> Dict[str, Any]:
    """Extract visible text from an element."""
    selector_js = _escape_js(selector)

    expression = f"""
(() => {{
    const element = document.querySelector({selector_js});
    if (!element) return null;
    return element.innerText ?? element.textContent ?? "";
}})()
"""

    content = _evaluate(expression)

    if content is None:
        raise ValueError(f"Element not found: {selector}")

    return {
        "success": True,
        "action": "extract",
        "selector": selector,
        "text": str(content),
    }


def _screenshot(selector: str) -> Dict[str, Any]:
    """Capture a screenshot of a selected element."""
    selector_js = _escape_js(selector)

    node_result = _command("DOM.getDocument")
    root_node_id = node_result["root"]["nodeId"]

    query_result = _command(
        "DOM.querySelector",
        {
            "nodeId": root_node_id,
            "selector": selector,
        },
    )

    node_id = query_result.get("nodeId")

    if not node_id:
        raise ValueError(f"Element not found: {selector}")

    box_result = _command(
        "DOM.getBoxModel",
        {"nodeId": node_id},
    )

    model = box_result.get("model")
    if not model:
        raise RuntimeError("Could not determine element bounds.")

    quad = model["content"]

    x_values = quad[0::2]
    y_values = quad[1::2]

    left = min(x_values)
    top = min(y_values)
    right = max(x_values)
    bottom = max(y_values)

    width = max(1, right - left)
    height = max(1, bottom - top)

    screenshot = _command(
        "Page.captureScreenshot",
        {
            "format": "png",
            "clip": {
                "x": left,
                "y": top,
                "width": width,
                "height": height,
                "scale": 1,
            },
            "fromSurface": True,
        },
    )

    image_data = screenshot.get("data", "")

    return {
        "success": True,
        "action": "screenshot",
        "selector": selector,
        "format": "png",
        "base64": image_data,
        "size": len(base64.b64decode(image_data)) if image_data else 0,
    }


def browser_automation(
    action: str,
    url: str = "",
    selector: str = "",
    text: str = "",
) -> Dict[str, Any]:
    """Execute a controlled browser-automation operation."""

    action = action.strip().lower()

    if action not in SUPPORTED_ACTIONS:
        raise ValueError(
            f"Unsupported browser-automation action: {action}"
        )

    if action == "status":
        version = _cdp_version()

        if version is None:
            return {
                "success": True,
                "action": "status",
                "backend_available": True,
                "backend": "chromium_cdp",
                "running": False,
                "message": "Chromium is installed and can be started through CDP.",
            }

        return {
            "success": True,
            "action": "status",
            "backend_available": True,
            "backend": "chromium_cdp",
            "running": True,
            "browser": version.get("Browser"),
            "protocol_version": version.get("Protocol-Version"),
        }

    if action == "open":
        if not url.strip():
            raise ValueError("URL cannot be empty.")

        return _open(url)

    if action in {"click", "type", "extract", "screenshot"}:
        if not selector.strip():
            raise ValueError("Selector cannot be empty.")

    if action == "type" and not text:
        raise ValueError("Text cannot be empty.")

    if action == "click":
        return _click(selector)

    if action == "type":
        return _type(selector, text)

    if action == "extract":
        return _extract(selector)

    if action == "screenshot":
        return _screenshot(selector)

    raise ValueError(f"Unsupported browser-automation action: {action}")


def register_browser_automation_implementation(executor: Any) -> None:
    """Register the browser-automation implementation with a ToolExecutor."""
    executor.register_implementation(
        "browser_automation",
        browser_automation,
    )
