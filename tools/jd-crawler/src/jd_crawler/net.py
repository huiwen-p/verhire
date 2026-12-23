"""HTTP client "lịch sự": tôn trọng robots.txt, giới hạn tốc độ, retry có backoff.

Client này KHÔNG cố vượt các cơ chế chống bot (Cloudflare challenge, CAPTCHA, đăng nhập).
Khi gặp trang chặn, nó trả về `BlockedError` để nơi gọi bỏ qua bản ghi đó.
"""

from __future__ import annotations

import logging
import random
import time
import urllib.robotparser
from typing import Any
from urllib.parse import urlsplit

import httpx

log = logging.getLogger(__name__)

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


class BlockedError(Exception):
    """Máy chủ trả về trang challenge/chặn bot — không được vượt qua."""


class RobotsDisallowed(Exception):
    pass


def looks_like_challenge(resp: httpx.Response) -> bool:
    if resp.status_code in (403, 503) and (
        "cf-mitigated" in resp.headers
        or resp.headers.get("server", "").lower() == "cloudflare"
        or "Just a moment" in resp.text[:2000]
        or "challenges.cloudflare.com" in resp.text[:5000]
    ):
        return True
    return "<title>Just a moment...</title>" in resp.text[:2000]


class PoliteClient:
    def __init__(
        self,
        delay: float = 3.0,
        jitter: float = 1.5,
        max_retries: int = 3,
        timeout: float = 30.0,
        user_agent: str = DEFAULT_UA,
        respect_robots: bool = True,
    ) -> None:
        self.delay = delay
        self.jitter = jitter
        self.max_retries = max_retries
        self.respect_robots = respect_robots
        self.user_agent = user_agent
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.client = httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={
                "User-Agent": user_agent,
                "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
            },
        )

    # ---- robots.txt -------------------------------------------------------
    def _robots_for(self, url: str) -> urllib.robotparser.RobotFileParser | None:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            rp: urllib.robotparser.RobotFileParser | None = urllib.robotparser.RobotFileParser()
            try:
                r = self.client.get(f"{origin}/robots.txt")
                ctype = r.headers.get("content-type", "")
                if r.status_code == 200 and "text/plain" in ctype:
                    assert rp is not None
                    rp.parse(r.text.splitlines())
                else:
                    rp = None  # không có robots.txt hợp lệ -> không có ràng buộc
            except httpx.HTTPError:
                rp = None
            self._robots[origin] = rp
        return self._robots[origin]

    def check_robots(self, url: str) -> None:
        if not self.respect_robots:
            return
        rp = self._robots_for(url)
        if rp is not None and not rp.can_fetch(self.user_agent, url):
            raise RobotsDisallowed(url)

    # ---- rate limit -------------------------------------------------------
    def _throttle(self, host: str) -> None:
        last = self._last_request.get(host)
        wait = self.delay + random.uniform(0, self.jitter)
        if last is not None:
            remaining = wait - (time.monotonic() - last)
            if remaining > 0:
                time.sleep(remaining)
        self._last_request[host] = time.monotonic()

    # ---- request ----------------------------------------------------------
    def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        self.check_robots(url)
        host = urlsplit(url).netloc
        backoff = max(self.delay, 5.0)
        for attempt in range(1, self.max_retries + 1):
            self._throttle(host)
            try:
                resp = self.client.request(method, url, **kwargs)
            except httpx.TransportError as e:
                log.warning("Lỗi mạng %s (lần %d): %s", url, attempt, e)
                time.sleep(backoff * attempt)
                continue
            if looks_like_challenge(resp):
                raise BlockedError(f"{resp.status_code} challenge tại {url}")
            if resp.status_code == 429 or resp.status_code >= 500:
                retry_after = resp.headers.get("retry-after", "")
                sleep_s = float(retry_after) if retry_after.isdigit() else backoff * attempt
                log.warning("HTTP %d %s, nghỉ %.0fs", resp.status_code, url, sleep_s)
                time.sleep(min(sleep_s, 300))
                continue
            return resp
        raise httpx.HTTPError(f"Hết lượt thử cho {url}")

    def get(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def close(self) -> None:
        self.client.close()
