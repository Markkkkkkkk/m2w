#!/usr/bin/python3
# -*- coding: utf-8 -*-
# @Time    : 2023/2/17 4:36
# @Author  : Suzuran
# @FileName: shuoshuoCategories.py
# @Software: PyCharm

import asyncio
import math
import urllib.parse
import httpx

from .utils import (
    DEFAULT_TIMEOUT,
    ensure_wp_success,
    extract_existing_term_id,
    register_taxonomy_alias,
)


async def __shuoshuoCategories_request(self, client: httpx.AsyncClient, page_num: int):
    resp = await client.get(
        self.url + f"wp-json/wp/v2/shuoshuo_category?page={page_num}&per_page=30"
    )
    ensure_wp_success(resp, "Require shuoshuo category lists")

    for category in resp.json():
        register_taxonomy_alias(
            self.categories_dict["littleTalk"],
            category["id"],
            category.get("name"),
            urllib.parse.unquote(category.get("slug", "")),
        )


async def get_all_shuoshuoCategories(self, verbose) -> None:
    """
    获取所有的说说类别信息（带限流、超时、重试）
    """
    timeout = getattr(self, "timeout", DEFAULT_TIMEOUT)
    semaphore = asyncio.Semaphore(5)

    async def fetch_with_retry(page_num, retries=3):
        for attempt in range(retries):
            try:
                async with semaphore:
                    async with httpx.AsyncClient(timeout=timeout) as client:
                        await __shuoshuoCategories_request(self, client, page_num)
                        return
            except (httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RequestError, RuntimeError) as e:
                if attempt < retries - 1:
                    await asyncio.sleep(2 ** attempt)
                else:
                    print(f"请求失败: 说说分类第 {page_num} 页 - {e}")
                    raise

    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.get(self.url + "wp-json/wp/v2/shuoshuo_category?page=1&per_page=100")
        resp.raise_for_status()
        categories_num = int(resp.headers.get("x-wp-total", len(resp.json())))

    page_num = math.ceil(categories_num / 30)
    tasks = [fetch_with_retry(page) for page in range(1, page_num + 1)]
    await asyncio.gather(*tasks)

    if verbose:
        print(f"Get littleTalk category lists complete! 共获取 {categories_num} 个分类")


def create_custom_taxonomy_term(self, taxonomy_name: str, term_name: str) -> int:
    """
    给自定义分类法创建 term
    :param taxonomy_name: 自定义分类法名，比如 "shuoshuo_category"
    :param term_name: 分类名
    :return: 创建的 term ID
    """
    timeout = getattr(self, "timeout", DEFAULT_TIMEOUT)
    resp = httpx.post(
        url=self.url + f"wp-json/wp/v2/{taxonomy_name}",
        headers=self.wp_header,
        json={"name": term_name},
        timeout=timeout,
    )
    existing_id = extract_existing_term_id(resp)
    if existing_id is not None:
        register_taxonomy_alias(self.categories_dict["littleTalk"], existing_id, term_name)
        return existing_id

    ensure_wp_success(resp, f"Create {taxonomy_name} '{term_name}'")
    payload = resp.json()
    term_id = int(payload["id"])
    register_taxonomy_alias(
        self.categories_dict["littleTalk"],
        term_id,
        term_name,
        payload.get("name"),
        urllib.parse.unquote(payload.get("slug", "")),
    )
    return term_id
