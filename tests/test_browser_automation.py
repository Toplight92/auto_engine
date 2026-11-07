import pytest

from app.tools.implementations import browser_automation as browser


class TestBrowserURLSecurity:
    def test_https_public_url_allowed(self):
        browser._validate_url("https://example.com")

    def test_http_public_url_allowed(self):
        browser._validate_url("http://example.com")

    def test_file_scheme_rejected(self):
        with pytest.raises(ValueError):
            browser._validate_url("file:///etc/passwd")

    def test_javascript_scheme_rejected(self):
        with pytest.raises(ValueError):
            browser._validate_url("javascript:alert(1)")

    def test_localhost_rejected(self):
        with pytest.raises(ValueError):
            browser._validate_url("http://localhost")

    def test_loopback_rejected(self):
        with pytest.raises(ValueError):
            browser._validate_url("http://127.0.0.1:8080")

    def test_private_network_rejected(self):
        with pytest.raises(ValueError):
            browser._validate_url("http://192.168.1.10")

    def test_link_local_rejected(self):
        with pytest.raises(ValueError):
            browser._validate_url("http://169.254.169.254")

    def test_embedded_credentials_rejected(self):
        with pytest.raises(ValueError):
            browser._validate_url("https://user:password@example.com")


class TestBrowserCDPSecurity:
    def test_local_websocket_allowed(self, monkeypatch):
        monkeypatch.setattr(
            browser,
            "_start_chromium",
            lambda: None,
        )
        monkeypatch.setattr(
            browser,
            "_target_websocket_url",
            lambda: f"ws://{browser.CDP_HOST}:{browser.CDP_PORT}/devtools/page/abc",
        )

        class FakeSocket:
            connected = True

        monkeypatch.setattr(
            browser.websocket,
            "create_connection",
            lambda url, timeout: FakeSocket(),
        )

        browser._browser_ws = None

        result = browser._connect()

        assert result.connected is True

    def test_remote_websocket_rejected(self, monkeypatch):
        monkeypatch.setattr(
            browser,
            "_start_chromium",
            lambda: None,
        )
        monkeypatch.setattr(
            browser,
            "_target_websocket_url",
            lambda: "ws://192.168.1.20:9222/devtools/page/abc",
        )

        browser._browser_ws = None

        with pytest.raises(RuntimeError, match="not local"):
            browser._connect()

    def test_wrong_websocket_port_rejected(self, monkeypatch):
        monkeypatch.setattr(
            browser,
            "_start_chromium",
            lambda: None,
        )
        monkeypatch.setattr(
            browser,
            "_target_websocket_url",
            lambda: f"ws://{browser.CDP_HOST}:9999/devtools/page/abc",
        )

        browser._browser_ws = None

        with pytest.raises(RuntimeError, match="unexpected port"):
            browser._connect()

    def test_invalid_websocket_scheme_rejected(self, monkeypatch):
        monkeypatch.setattr(
            browser,
            "_start_chromium",
            lambda: None,
        )
        monkeypatch.setattr(
            browser,
            "_target_websocket_url",
            lambda: "http://127.0.0.1:9222/devtools/page/abc",
        )

        browser._browser_ws = None

        with pytest.raises(RuntimeError, match="invalid CDP websocket"):
            browser._connect()


class TestBrowserDispatcher:
    def test_unsupported_action_rejected(self):
        with pytest.raises(ValueError, match="Unsupported browser-automation action"):
            browser.browser_automation("delete")

    def test_open_requires_url(self):
        with pytest.raises(ValueError, match="URL cannot be empty"):
            browser.browser_automation("open")

    def test_selector_actions_require_selector(self):
        for action in ("click", "type", "extract", "screenshot"):
            with pytest.raises(ValueError, match="Selector cannot be empty"):
                browser.browser_automation(action, text="hello")

    def test_type_requires_text(self):
        with pytest.raises(ValueError, match="Text cannot be empty"):
            browser.browser_automation(
                "type",
                selector="#email",
            )
