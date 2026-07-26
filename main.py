"""TicketAssistant 应用入口。"""

from __future__ import annotations

import argparse
import sys
from logging import Logger
from pathlib import Path
from typing import Any

import yaml

from core.logger import setup_logger


PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_PATH = PROJECT_ROOT / "config.yaml"
REQUIRED_CONFIG_KEYS = {
    "platform",
    "url",
    "session",
    "tickets",
    "quantity",
    "sale_time",
}


def load_config(config_path: Path = CONFIG_PATH) -> dict[str, Any]:
    """读取并进行最小结构校验，避免后续阶段使用错误配置。"""
    if not config_path.is_file():
        raise FileNotFoundError(f"配置文件不存在：{config_path}")

    with config_path.open("r", encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)

    if not isinstance(config, dict):
        raise ValueError("config.yaml 顶层必须是键值结构")

    missing_keys = sorted(REQUIRED_CONFIG_KEYS - config.keys())
    if missing_keys:
        raise ValueError(f"config.yaml 缺少配置项：{', '.join(missing_keys)}")

    if not isinstance(config["tickets"], list) or not config["tickets"]:
        raise ValueError("tickets 必须是非空列表")

    if not isinstance(config["quantity"], int) or config["quantity"] < 1:
        raise ValueError("quantity 必须是大于 0 的整数")

    return config


def run_environment_check(config: dict[str, Any], logger: Logger) -> int:
    """运行配置和日志环境自检。"""
    logger.info("TicketAssistant V1.0 基础环境检查完成")
    logger.info("当前平台：%s", config["platform"])

    if not str(config["url"]).strip():
        logger.warning("尚未配置赛事链接，请在 config.yaml 的 url 中填写")

    print("项目结构和基础配置有效。")
    return 0


def run_manual_login(config: dict[str, Any], logger: Logger) -> int:
    """打开票务页面，等待用户手动登录后保存浏览器状态。"""
    if str(config["platform"]).strip().lower() != "bilibili":
        logger.error("V1.0 仅支持 bilibili 平台")
        return 1

    url = str(config["url"]).strip()
    if not url:
        logger.error("请先在 config.yaml 的 url 中填写实际票务链接")
        return 1

    try:
        from core.browser import BrowserManager, BrowserManagerError
    except ModuleNotFoundError as error:
        if error.name == "playwright":
            logger.error("Playwright 尚未安装，请先执行：python -m pip install -r requirements.txt")
            return 1
        raise

    storage_state_path = PROJECT_ROOT / "storage_state" / "bilibili.json"

    try:
        with BrowserManager(storage_state_path, logger=logger) as browser:
            browser.open_page(url)
            print("请在浏览器中手动完成登录。程序不会读取或填写账号密码。")
            input("确认登录成功后，回到这里按 Enter 保存登录状态……")
            browser.save_storage_state()
    except KeyboardInterrupt:
        logger.warning("用户取消了登录状态保存")
        return 130
    except BrowserManagerError as error:
        logger.error("%s", error)
        logger.info("若 Chromium 尚未安装，请执行：python -m playwright install chromium")
        return 1

    print("登录状态保存成功。后续启动将自动加载该状态。")
    return 0


def build_argument_parser() -> argparse.ArgumentParser:
    """创建命令行参数解析器。"""
    parser = argparse.ArgumentParser(description="TicketAssistant V1.0")
    parser.add_argument(
        "--login",
        action="store_true",
        help="打开浏览器进行人工登录，并保存登录状态",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """加载配置并执行环境检查或首次登录流程。"""
    arguments = build_argument_parser().parse_args(argv)
    logger = setup_logger(PROJECT_ROOT / "logs")

    try:
        config = load_config()
    except (OSError, ValueError, yaml.YAMLError) as error:
        logger.exception("配置检查失败：%s", error)
        return 1

    if arguments.login:
        return run_manual_login(config, logger)
    return run_environment_check(config, logger)


if __name__ == "__main__":
    sys.exit(main())
