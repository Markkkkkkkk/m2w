#!/usr/bin/python3
# -*- coding: utf-8 -*-
# @Time    : 2023/2/17 4:36
# @Author  : Suzuran
# @FileName: articleCategories.py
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


async def __articleCategories_request(self, client: httpx.AsyncClient, page_num: int):
    article_resp = await client.get(
        self.url + f"wp-json/wp/v2/categories?page={page_num}&per_page=30"
    )
    ensure_wp_success(article_resp, "Require article category lists")

    for category in article_resp.json():
        register_taxonomy_alias(
            self.categories_dict["article"],
            category["id"],
            category.get("name"),
            urllib.parse.unquote(category.get("slug", "")),
        )


async def get_all_articleCategories(self, verbose) -> None:
    """
    获取所有的类别信息（带限流、超时、重试，保留原逻辑）
    """
    timeout = getattr(self, "timeout", DEFAULT_TIMEOUT)
    semaphore = asyncio.Semaphore(5)

    async def fetch_with_retry(page_num, retries=3):
        for attempt in range(retries):
            try:
                async with semaphore:
                    async with httpx.AsyncClient(timeout=timeout) as client:
                        await __articleCategories_request(self, client, page_num)
                        return
            except (httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RequestError, RuntimeError) as e:
                if attempt < retries - 1:
                    await asyncio.sleep(2 ** attempt)
                else:
                    print(f"请求失败: 分类第 {page_num} 页 - {e}")
                    raise

    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.get(self.url + "wp-json/wp/v2/categories?page=1&per_page=1")
        resp.raise_for_status()
        categories_num = int(resp.headers["x-wp-total"])

    page_num = math.ceil(categories_num / 30)
    tasks = [fetch_with_retry(page) for page in range(1, page_num + 1)]
    await asyncio.gather(*tasks)

    if verbose:
        print(f"Get article category lists complete! 共获取 {categories_num} 个分类")


def create_articleCategory(self, category_name: str) -> int:
    """
    创建category
    @param self:
    @param category_name: 类别名
    @return: 创建category的id
    """
    timeout = getattr(self, "timeout", DEFAULT_TIMEOUT)
    resp = httpx.post(
        timeout=timeout,
        url=self.url + "wp-json/wp/v2/categories",
        headers=self.wp_header,
        json={"name": category_name},
    )
    existing_id = extract_existing_term_id(resp)
    if existing_id is not None:
        register_taxonomy_alias(self.categories_dict["article"], existing_id, category_name)
        return existing_id

    ensure_wp_success(resp, f"Create article category '{category_name}'")
    payload = resp.json()
    category_id = int(payload["id"])
    register_taxonomy_alias(
        self.categories_dict["article"],
        category_id,
        category_name,
        payload.get("name"),
        urllib.parse.unquote(payload.get("slug", "")),
    )
    return category_id
