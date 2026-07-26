"""BrowserManager 单元测试，不启动真实浏览器。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from playwright.sync_api import Error as PlaywrightError

from core.browser import (
    BrowserManager,
    BrowserNotStartedError,
    PageLoadError,
)


class BrowserManagerTests(unittest.TestCase):
    """验证浏览器生命周期及状态文件逻辑。"""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.state_path = Path(self.temp_dir.name) / "bilibili.json"

        self.playwright_starter_patch = patch("core.browser.sync_playwright")
        self.sync_playwright = self.playwright_starter_patch.start()
        self.addCleanup(self.playwright_starter_patch.stop)

        self.playwright = MagicMock()
        self.browser = MagicMock()
        self.context = MagicMock()
        self.page = MagicMock()

        self.sync_playwright.return_value.start.return_value = self.playwright
        self.playwright.chromium.launch.return_value = self.browser
        self.browser.new_context.return_value = self.context
        self.context.new_page.return_value = self.page
        self.page.is_closed.return_value = False
        self.page.goto.return_value = MagicMock(status=200)

    def test_start_without_state_creates_clean_context(self) -> None:
        manager = BrowserManager(self.state_path)

        manager.start()

        self.playwright.chromium.launch.assert_called_once_with(headless=False)
        self.browser.new_context.assert_called_once_with(
            locale="zh-CN",
            viewport={"width": 1280, "height": 800},
        )
        self.assertFalse(manager.storage_state_loaded)
        manager.close()

    def test_start_loads_existing_storage_state(self) -> None:
        self.state_path.write_text('{"cookies": [], "origins": []}', encoding="utf-8")
        manager = BrowserManager(self.state_path)

        manager.start()

        context_options = self.browser.new_context.call_args.kwargs
        self.assertEqual(context_options["storage_state"], str(self.state_path))
        self.assertTrue(manager.storage_state_loaded)
        manager.close()

    def test_invalid_state_falls_back_to_clean_context(self) -> None:
        self.state_path.write_text("invalid", encoding="utf-8")
        self.browser.new_context.side_effect = [
            PlaywrightError("invalid state"),
            self.context,
        ]
        manager = BrowserManager(self.state_path)

        manager.start()

        self.assertEqual(self.browser.new_context.call_count, 2)
        self.assertFalse(manager.storage_state_loaded)
        manager.close()

    def test_open_page_rejects_invalid_url(self) -> None:
        manager = BrowserManager(self.state_path)
        manager.start()

        with self.assertRaises(PageLoadError):
            manager.open_page("not-a-url")

        manager.close()

    def test_open_page_and_save_state(self) -> None:
        def write_state(*, path: str) -> None:
            Path(path).write_text('{"cookies": [], "origins": []}', encoding="utf-8")

        self.context.storage_state.side_effect = write_state
        manager = BrowserManager(self.state_path, navigation_timeout_ms=15_000)
        manager.start()

        opened_page = manager.open_page("https://show.bilibili.com/")
        saved_path = manager.save_storage_state()

        self.assertIs(opened_page, self.page)
        self.page.set_default_timeout.assert_called_once_with(15_000)
        self.page.goto.assert_called_once_with(
            "https://show.bilibili.com/",
            wait_until="domcontentloaded",
            timeout=15_000,
        )
        self.assertEqual(saved_path, self.state_path)
        self.assertTrue(self.state_path.is_file())
        manager.close()

    def test_create_page_requires_started_browser(self) -> None:
        manager = BrowserManager(self.state_path)

        with self.assertRaises(BrowserNotStartedError):
            manager.create_page()


if __name__ == "__main__":
    unittest.main()
