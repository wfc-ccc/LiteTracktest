"""页面对象基类：Playwright 版。

约定：
1. 每个页面对象持有一个 Playwright ``Page``，定位器一律用字符串：
   CSS 直接写（``.navbar__title``），XPath 写 ``xpath=//tr[...]``；
2. 等待交给 Playwright 自身（``locator.wait_for`` / ``expect``），不再造 WebDriverWait
   那一套；页面对象里仍然不许出现 ``time.sleep``；
3. 为了逐页迁移，``Loc`` 对 Locator 做了 Selenium 风格属性兼容（``.text`` /
   ``is_displayed()`` / ``send_keys()`` / ``find_elements()``）。新写的代码请直接用
   Playwright 原生方法（``inner_text()`` / ``is_visible()`` / ``fill()`` / ``press()``），
   兼容属性只留给还没迁完的老页面。
"""
from __future__ import annotations

import re
import time
from typing import Iterable

from playwright.sync_api import Locator, Page, expect

DEFAULT_TIMEOUT_MS = 10_000

# Selenium 风格的 By 常量 → Playwright 选择器前缀，只用于兼容还没迁完的元组定位器
_BY_PREFIX = {
    "xpath": "xpath=",
    "css selector": "",
    "tag name": "",
    "class name": ".",
}


def to_selector(locator) -> str:
    """把 ``(By, value)`` 元组或字符串统一成 Playwright 选择器。"""
    if isinstance(locator, str):
        return locator
    if isinstance(locator, (tuple, list)) and len(locator) == 2:
        by, value = locator
        prefix = _BY_PREFIX.get(str(by).lower())
        if prefix is None:
            raise ValueError(f"不支持的选择器类型：{by}")
        return f"{prefix}{value}"
    raise TypeError(f"定位器必须是字符串或 (By, value) 元组，收到 {locator!r}")


# Selenium Keys.X → Playwright 键名，仅兼容层用
_KEYS = {
    "CONTROL": "Control", "SHIFT": "Shift", "ALT": "Alt", "META": "Meta",
    "ENTER": "Enter", "RETURN": "Enter", "TAB": "Tab", "ESCAPE": "Escape",
    "DELETE": "Delete", "BACKSPACE": "Backspace", "ARROW_UP": "ArrowUp",
    "ARROW_DOWN": "ArrowDown", "ARROW_LEFT": "ArrowLeft", "ARROW_RIGHT": "ArrowRight",
    "SPACE": " ", "HOME": "Home", "END": "End",
}


class WaitTimeout(AssertionError):
    """轮询超时（替代 selenium 的 TimeoutException，捕获它写 ``except WaitTimeout``）。"""


class _CondDriver:
    """给「condition(driver)」这种老式回调用的最小适配器，只提供查找能力。"""

    def __init__(self, page: Page):
        self._page = page

    @staticmethod
    def _sel(args) -> str:
        if len(args) == 1:
            return to_selector(args[0])
        return to_selector((args[0], args[1]))

    def find_elements(self, *locator) -> list["Loc"]:
        return [Loc(el) for el in self._page.locator(self._sel(locator)).all()]

    def find_element(self, *locator) -> "Loc":
        return Loc(self._page.locator(self._sel(locator)).first)


class Loc:
    """Locator 的薄包装：原生方法一律透传，额外提供老代码常用的几个入口。"""

    def __init__(self, locator: Locator):
        self._loc = locator

    # ---- 原生透传 ----
    def __getattr__(self, item):
        return getattr(self._loc, item)

    def __repr__(self) -> str:
        return f"Loc({self._loc})"

    # ---- Selenium 风格兼容 ----
    @property
    def text(self) -> str:
        try:
            return self._loc.inner_text()
        except Exception:
            return ""

    def is_displayed(self) -> bool:
        return self._loc.is_visible()

    def is_enabled(self) -> bool:
        return self._loc.is_enabled()

    def click(self, *args, **kwargs):
        return self._loc.click(*args, **kwargs)

    def clear(self) -> None:
        self._loc.fill("")

    def send_keys(self, *keys) -> None:
        """按 Selenium 语义发键：普通字符串走 type，Keys.X 走 press，文件框走 set_input_files。"""
        if len(keys) == 1 and isinstance(keys[0], str) and self._is_file_input():
            self._loc.set_input_files(keys[0])
            return

        buffers: list[str] = []
        pending_mods: list[str] = []
        modifiers = {"Control", "Shift", "Alt", "Meta"}

        def flush():
            if buffers:
                text = "".join(buffers)
                buffers.clear()
                if len(text) > 60 or "\n" in text:
                    # 长文本（知识库正文这类多行内容）用 fill：快且不超时
                    try:
                        self._loc.fill(text)
                        return
                    except Exception:
                        pass
                # 短文本用逐字符输入：光标处追加，Shift+Enter 换行语义才对
                self._loc.type(text, delay=0)

        def send_press(name: str):
            if pending_mods:
                self._loc.press("+".join(pending_mods + [name]))
                pending_mods.clear()
            else:
                self._loc.press(name)

        for key in keys:
            name = _KEYS.get(str(key).upper()) if isinstance(key, str) else None
            if name:
                flush()
                if name in modifiers:
                    pending_mods.append(name)
                else:
                    send_press(name)
            elif isinstance(key, str):
                flush()
                if pending_mods:
                    # Control + "a" 这种组合：把字符和修饰键拼成一次按键
                    self._loc.press("+".join(pending_mods + [key]))
                    pending_mods.clear()
                else:
                    buffers.append(key)
            else:
                flush()
                send_press(str(key))
        flush()
        if pending_mods:
            pending_mods.clear()

    def _is_file_input(self) -> bool:
        try:
            return (self._loc.get_attribute("type") or "").lower() == "file"
        except Exception:
            return False

    def get_attribute(self, name: str):
        """``value`` 要读 property（DOM 属性不会随输入更新），其余照常读 attribute。"""
        if name == "value":
            try:
                return self._loc.input_value()
            except Exception:
                return self._loc.get_attribute(name)
        return self._loc.get_attribute(name)

    def find_elements(self, by, value=None) -> list["Loc"]:
        """子元素列表：``find_elements(".x")`` 或 ``find_elements(By.X, ".x")`` 都行。"""
        sel = to_selector(by) if value is None else to_selector((by, value))
        return [Loc(el) for el in self._loc.locator(sel).all()]

    def find_element(self, by, value=None) -> "Loc":
        sel = to_selector(by) if value is None else to_selector((by, value))
        return Loc(self._loc.locator(sel).first)

    def value_of_css_property(self, name: str) -> str:
        return self._loc.evaluate(
            f"node => getComputedStyle(node).getPropertyValue('{name}')"
        )

    def get_screenshot(self, path: str) -> None:
        self._loc.screenshot(path=path)


class BasePage:
    def __init__(self, page: Page, base_url: str):
        self.page = page
        self.base_url = base_url.rstrip("/")

    # ================= 基础动作 =================
    def open_path(self, path: str) -> None:
        self.page.goto(f"{self.base_url}{path}", wait_until="domcontentloaded")

    def goto(self, path: str) -> None:
        self.open_path(path)

    def loc(self, locator) -> Loc:
        """定位器 → Loc（单个元素，不等待；等待交给调用方）。"""
        return Loc(self.page.locator(to_selector(locator)).first)

    def locs(self, locator) -> list[Loc]:
        """当前匹配到的所有元素（对应 Selenium 的 find_elements）。"""
        return [Loc(el) for el in self.page.locator(to_selector(locator)).all()]

    def locator(self, locator) -> Locator:
        """需要 Playwright 原生能力（``expect`` / ``.nth`` / ``.filter``）时用这个。"""
        return self.page.locator(to_selector(locator))

    def visible(self, locator, timeout: float = 10) -> Loc:
        """等元素可见并返回它。

        兼容老页面：ElUpload 的 ``input[type=file]`` 等元素天生隐藏在 DOM 里
        （Selenium 时代直接 find_element 就够），可见性等不到时退回「已挂载」。
        """
        el = self.locator(locator).first
        try:
            el.wait_for(state="visible", timeout=timeout * 1000)
        except Exception:
            el.wait_for(state="attached", timeout=2000)
        return Loc(el)

    def pick_visible(self, locator, timeout: float = 10) -> Loc:
        """在所有匹配项里挑「当前可见的那一个」并返回。

        Element Plus 的下拉面板会重复挂 DOM，旧面板留着 ``display:none``，
        直接取 ``.first`` 会拿到隐藏的那个，等可见就永远等不到。
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            for el in self.page.locator(to_selector(locator)).all():
                try:
                    if el.is_visible():
                        return Loc(el)
                except Exception:
                    continue
            self.page.wait_for_timeout(200)
        raise AssertionError(f"没有可见的匹配项：{locator!r}（等待 {timeout}s）")

    def clickable(self, locator, timeout: float = 10) -> Loc:
        """等元素可见可用（Playwright 点击自带可点性检查，这里只是保留旧接口）。"""
        el = self.locator(locator).first
        el.wait_for(state="visible", timeout=timeout * 1000)
        return Loc(el)

    def click(self, locator, timeout: float = 10, force: bool = False) -> None:
        self.locator(locator).first.click(timeout=timeout * 1000, force=force)

    def js_click(self, locator, timeout: float = 10) -> None:
        """点击被遮挡的按钮（Element Plus 浮动层盖住时用）。"""
        el = self.locator(locator).first
        el.wait_for(state="attached", timeout=timeout * 1000)
        el.evaluate("node => node.click()")

    def type_text(self, locator, text: str, timeout: float = 10) -> None:
        el = self.clickable(locator, timeout)
        el.fill("")
        el.fill(str(text))

    def fill_js(self, locator, value: str, timeout: float = 10) -> None:
        """直接写 value 并抛 input/change（绕过输入框的 composition，语义同旧 execute_script）。"""
        el = self.visible(locator, timeout)
        el.evaluate(
            """(node, v) => {
                const proto = node.tagName === 'TEXTAREA'
                    ? window.HTMLTextAreaElement.prototype
                    : window.HTMLInputElement.prototype;
                Object.getOwnPropertyDescriptor(proto, 'value').set.call(node, v);
                node.dispatchEvent(new Event('input', { bubbles: true }));
                node.dispatchEvent(new Event('change', { bubbles: true }));
            }""",
            value,
        )

    def text_of(self, locator, timeout: float = 10) -> str:
        return self.visible(locator, timeout).inner_text().strip()

    def texts_of(self, locator) -> list[str]:
        return [t.strip() for t in self.locator(locator).all_inner_texts()]

    def count(self, locator) -> int:
        return self.locator(locator).count()

    def exists(self, locator, timeout: float = 1) -> bool:
        try:
            self.locator(locator).first.wait_for(state="attached", timeout=timeout * 1000)
            return True
        except Exception:
            return False

    def is_visible(self, locator, timeout: float = 1) -> bool:
        try:
            self.locator(locator).first.wait_for(state="visible", timeout=timeout * 1000)
            return True
        except Exception:
            return False

    def wait_hidden(self, locator, timeout: float = 10) -> bool:
        try:
            self.locator(locator).first.wait_for(state="hidden", timeout=timeout * 1000)
            return True
        except Exception:
            return False

    def wait_url(self, fragment: str, timeout: float = 10) -> None:
        expect(self.page).to_have_url(re.compile(re.escape(fragment)), timeout=timeout * 1000)

    def press(self, locator, key: str, timeout: float = 10) -> None:
        self.visible(locator, timeout).press(key)

    def wait_loading_gone(self, timeout: float = 10) -> None:
        """等页面 loading 遮罩消失（替代旧代码里的 sleep）。"""
        try:
            expect(self.page.locator(".el-loading-mask").first).to_be_hidden(timeout=timeout * 1000)
        except Exception:
            pass

    def wait_until(self, fn, timeout: float = 10, interval: float = 0.25, message: str = ""):
        """轮询到 fn() 返回真值。

        有些页面的就绪条件是「多个选择器里任意一个存在」「数值连续三轮一致」这类
        自定义判定，用 ``expect`` 不好表达，统一走这个轮询助手（不是 time.sleep 空等，
        每次循环都在真实查询 DOM）。
        """
        deadline = time.time() + timeout
        last_error = None
        while time.time() < deadline:
            try:
                value = fn()
                if value:
                    return value
            except Exception as exc:  # 元素被重渲染时定位会瞬时报错，继续轮询
                last_error = exc
            self.page.wait_for_timeout(int(interval * 1000))
        if message:
            raise AssertionError(message)
        raise AssertionError(f"{timeout}s 内条件未成立（最后一次异常：{last_error}）")

    def cond_driver(self) -> _CondDriver:
        """给老式 ``lambda d: d.find_elements(...)`` 回调用。"""
        return _CondDriver(self.page)

    def waiter(self, timeout: float, poll: float = 0.25):
        """返回一个 ``.until(fn)`` 对象，fn 收到的是只带查找能力的适配器。

        给「condition(driver) -> 真值」这类老式回调用：语义与 WebDriverWait 一致，
        但底层就是 ``wait_until`` 轮询，超时抛 ``WaitTimeout``。
        """
        return _Waiter(self.page, timeout, poll)


class _Waiter:
    """``.until(fn)`` 的最小实现：轮询 fn(适配器)，超时抛 WaitTimeout。"""

    def __init__(self, page: Page, timeout: float, poll: float):
        self._page = page
        self._timeout = timeout
        self._poll = poll
        self._cond = _CondDriver(page)

    def until(self, fn):
        deadline = time.time() + self._timeout
        last_error = None
        while time.time() < deadline:
            try:
                value = fn(self._cond)
                if value:
                    return value
            except Exception as exc:
                last_error = exc
            self._page.wait_for_timeout(int(self._poll * 1000))
        raise WaitTimeout(f"等待 {self._timeout}s 超时（最后一次异常：{last_error}）")
