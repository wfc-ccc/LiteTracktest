"""Playwright 版显式等待工具。

旧版是基于 WebDriverWait + expected_conditions 的封装，现在统一换成
Playwright 的 ``expect``：断言失败信息更清楚，而且 locator 自带重试。
"""
from __future__ import annotations

import re

from playwright.sync_api import Locator, Page, expect

DEFAULT_TIMEOUT = 10


def wait_for_element_visible(page: Page, selector: str, timeout: float = DEFAULT_TIMEOUT) -> Locator:
    """等元素可见。selector 用 Playwright 语法（CSS / ``xpath=...``）。"""
    el = page.locator(selector).first
    expect(el).to_be_visible(timeout=timeout * 1000)
    return el


def wait_for_element_clickable(page: Page, selector: str, timeout: float = DEFAULT_TIMEOUT) -> Locator:
    """等元素可见且不是 disabled。"""
    el = page.locator(selector).first
    expect(el).to_be_visible(timeout=timeout * 1000)
    expect(el).to_be_enabled(timeout=timeout * 1000)
    return el


def wait_for_url_contains(page: Page, fragment: str, timeout: float = DEFAULT_TIMEOUT) -> None:
    expect(page).to_have_url(re.compile(re.escape(fragment)), timeout=timeout * 1000)


def wait_for_first_displayed(page: Page, selector: str, timeout: float = DEFAULT_TIMEOUT) -> Locator:
    """等「匹配到的元素里第一个可见的那个」。

    Element Plus 的下拉面板常驻 DOM，关闭时只是 ``display: none``，
    直接取 first 会一直等隐藏的那个，所以要遍历一遍挑可见的。
    """
    locator = page.locator(selector)
    expect(locator.first).not_to_be_hidden(timeout=timeout * 1000)
    for el in locator.all():
        if el.is_visible():
            return el
    raise AssertionError(f"没有可见的元素：{selector}")


def wait_for_element_invisible(page: Page, selector: str, timeout: float = DEFAULT_TIMEOUT) -> None:
    expect(page.locator(selector).first).to_be_hidden(timeout=timeout * 1000)


def wait_for_element_not_disabled(page: Page, selector: str, timeout: float = DEFAULT_TIMEOUT) -> Locator:
    el = page.locator(selector).first
    expect(el).to_be_enabled(timeout=timeout * 1000)
    return el
