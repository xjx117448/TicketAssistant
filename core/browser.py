"""Playwright 浏览器生命周期与登录状态管理。"""

from __future__ import annotations

import logging
from pathlib import Path
from types import TracebackType
from urllib.parse import urlparse

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Error as PlaywrightError,
    Page,
    Playwright,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)


class BrowserManagerError(RuntimeError):
    """浏览器管理基础异常。"""


class BrowserLaunchError(BrowserManagerError):
    """Chromium 启动或上下文创建失败。"""


class PageLoadError(BrowserManagerError):
    """页面地址无效或加载失败。"""


class BrowserNotStartedError(BrowserManagerError):
    """在浏览器启动前调用了依赖浏览器的方法。"""


class BrowserManager:
    """集中管理 Chromium、页面以及 Playwright 登录状态。

    管理器只保存浏览器产生的 Cookie 和 localStorage，不读取或填写用户密码。
    """

    def __init__(
        self,
        storage_state_path: Path,
        *,
        headless: bool = False,
        navigation_timeout_ms: int = 30_000,
        logger: logging.Logger | None = None,
    ) -> None:
        if navigation_timeout_ms <= 0:
            raise ValueError("navigation_timeout_ms 必须大于 0")

        self.storage_state_path = Path(storage_state_path)
        self.headless = headless
        self.navigation_timeout_ms = navigation_timeout_ms
        self.logger = logger or logging.getLogger("TicketAssistant")

        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self.storage_state_loaded = False

    @property
    def is_started(self) -> bool:
        """浏览器上下文是否已经创建。"""
        return self._context is not None

    @property
    def page(self) -> Page | None:
        """返回当前主页面；尚未创建时返回 None。"""
        return self._page

    def start(self) -> "BrowserManager":
        """启动 Chromium，并在存在状态文件时尝试恢复登录状态。"""
        if self.is_started:
            return self

        self.logger.info("正在启动 Chromium 浏览器")

        try:
            self._playwright = sync_playwright().start()
            self._browser = self._playwright.chromium.launch(headless=self.headless)
            self._context = self._create_context()
        except (OSError, PlaywrightError, RuntimeError) as error:
            self._close_resources()
            raise BrowserLaunchError(f"Chromium 启动失败：{error}") from error

        self.logger.info("Chromium 浏览器启动完成")
        return self

    def _create_context(self) -> BrowserContext:
        """创建浏览器上下文，状态损坏时安全回退到未登录上下文。"""
        if self._browser is None:
            raise BrowserNotStartedError("Chromium 尚未启动")

        context_options = {
            "locale": "zh-CN",
            "viewport": {"width": 1280, "height": 800},
        }

        if not self.storage_state_path.is_file():
            self.logger.info("未发现登录状态，将使用全新浏览器会话")
            self.storage_state_loaded = False
            return self._browser.new_context(**context_options)

        try:
            context = self._browser.new_context(
                **context_options,
                storage_state=str(self.storage_state_path),
            )
        except (OSError, PlaywrightError) as error:
            self.logger.warning("登录状态加载失败，将使用全新会话：%s", error)
            self.storage_state_loaded = False
            return self._browser.new_context(**context_options)

        self.storage_state_loaded = True
        self.logger.info("已加载本地登录状态")
        return context

    def create_page(self) -> Page:
        """创建一个页面并设置默认操作超时。"""
        context = self._require_context()

        try:
            page = context.new_page()
            page.set_default_timeout(self.navigation_timeout_ms)
        except PlaywrightError as error:
            raise BrowserManagerError(f"页面创建失败：{error}") from error

        self._page = page
        self.logger.info("浏览器页面创建完成")
        return page

    def open_page(self, url: str) -> Page:
        """打开 HTTP(S) 页面，复用当前主页面。"""
        parsed_url = urlparse(url.strip())
        if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
            raise PageLoadError("赛事链接必须是有效的 http 或 https 地址")

        page = self._page
        if page is None or page.is_closed():
            page = self.create_page()

        self.logger.info("正在打开页面：%s", url)
        try:
            response = page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=self.navigation_timeout_ms,
            )
        except PlaywrightTimeoutError as error:
            raise PageLoadError("页面加载超时，请检查网络后重试") from error
        except PlaywrightError as error:
            raise PageLoadError(f"页面加载失败：{error}") from error

        if response is not None and response.status >= 400:
            self.logger.warning("页面返回 HTTP %s，页面可能暂时不可用", response.status)
        else:
            self.logger.info("页面加载完成")
        return page

    def save_storage_state(self) -> Path:
        """原子保存 Cookie 和 localStorage，避免留下半写入文件。"""
        context = self._require_context()
        self.storage_state_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = self.storage_state_path.with_suffix(
            f"{self.storage_state_path.suffix}.tmp"
        )

        try:
            context.storage_state(path=str(temporary_path))
            temporary_path.replace(self.storage_state_path)
        except (OSError, PlaywrightError) as error:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                self.logger.warning("临时登录状态文件清理失败：%s", temporary_path)
            raise BrowserManagerError(f"登录状态保存失败：{error}") from error

        self.storage_state_loaded = True
        self.logger.info("登录状态已保存到本机：%s", self.storage_state_path)
        return self.storage_state_path

    def close(self) -> None:
        """按依赖顺序关闭资源；重复调用是安全的。"""
        had_resources = any(
            resource is not None
            for resource in (self._context, self._browser, self._playwright)
        )
        self._close_resources()
        if had_resources:
            self.logger.info("浏览器已关闭")

    def _close_resources(self) -> None:
        """关闭已创建的资源，并保证内部状态恢复为空。"""
        resources = (
            ("浏览器上下文", self._context, "close"),
            ("浏览器", self._browser, "close"),
            ("Playwright", self._playwright, "stop"),
        )

        for resource_name, resource, close_method in resources:
            if resource is None:
                continue
            try:
                getattr(resource, close_method)()
            except (OSError, PlaywrightError) as error:
                self.logger.warning("%s关闭异常：%s", resource_name, error)

        self._page = None
        self._context = None
        self._browser = None
        self._playwright = None

    def _require_context(self) -> BrowserContext:
        if self._context is None:
            raise BrowserNotStartedError("请先调用 start() 启动浏览器")
        return self._context

    def __enter__(self) -> "BrowserManager":
        return self.start()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
