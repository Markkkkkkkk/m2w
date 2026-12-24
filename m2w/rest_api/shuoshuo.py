#!/usr/bin/python3
# -*- coding: utf-8 -*-
# @Time    : 2023/2/17 4:36
# @Author  : Suzuran
# @FileName: shuoshuo.py
# @Software: PyCharm

import asyncio
import math
import httpx

from .articles import normalize_title
from .utils import DEFAULT_TIMEOUT, ensure_wp_success


async def __shuoshuo_title_request(self, client: httpx.AsyncClient, page_num: int):
    resp = await client.get(
        self.url + f"wp-json/wp/v2/shuoshuo?page={page_num}&per_page=30"
    )
    ensure_wp_success(resp, "Require shuoshuo lists")

    for item in resp.json():
        raw_title = item["title"]["rendered"] if isinstance(item.get("title"), dict) else item.get("title", "")
        norm_title = normalize_title(raw_title)
        item_id = item["id"]
        if (
            norm_title not in self.title_dict["littleTalk"]
            or item_id > self.title_dict["littleTalk"][norm_title]
        ):
            self.title_dict["littleTalk"][norm_title] = item_id


async def get_all_shuoshuo(self, verbose: bool) -> None:
    """
    获取所有的说说信息（带限流、超时、重试）
    """
    timeout = getattr(self, "timeout", DEFAULT_TIMEOUT)
    semaphore = asyncio.Semaphore(5)

    async def fetch_with_retry(page_num, retries=3):
        for attempt in range(retries):
            try:
                async with semaphore:
                    async with httpx.AsyncClient(timeout=timeout) as client:
                        await __shuoshuo_title_request(self, client, page_num)
                        return
            except (httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RequestError, RuntimeError) as e:
                if attempt < retries - 1:
                    await asyncio.sleep(2 ** attempt)
                else:
                    print(f"请求失败: 说说第 {page_num} 页 - {e}")
                    raise

    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.get(self.url + "wp-json/wp/v2/shuoshuo?page=1&per_page=1")
        resp.raise_for_status()
        shuoshuo_num = int(resp.headers["x-wp-total"])

    page_num = math.ceil(shuoshuo_num / 30)
    tasks = [fetch_with_retry(page) for page in range(1, page_num + 1)]
    await asyncio.gather(*tasks)

    if verbose:
        print(f"Get shuoshuo lists complete! 共获取 {shuoshuo_num} 条说说")
