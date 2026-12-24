#!/usr/bin/python3
# -*- coding: utf-8 -*-
# @Time    : 2023/2/17 4:36
# @Author  : Suzuran
# @FileName: articles.py
# @Software: PyCharm

import asyncio
import math
import os
import re
import unicodedata
from html import unescape
from typing import Tuple

import frontmatter
import httpx

from .utils import DEFAULT_TIMEOUT, ensure_wp_success


_TITLE_TRANS_TABLE = str.maketrans({
    "\u2019": "'",
    "\u2018": "'",
    "\uff07": "'",
    "\u201c": "'",
    "\u201d": "'",
    "\uff42": "'",
    "\"": "'",
    "\u2013": "-",
    "\u2014": "-",
    "\u2010": "-",
    "\u2212": "-",
    "\ufe63": "-",
    "\uff5e": "~",
    "\u3000": " ",
    "\xa0": " ",
})


def normalize_title(raw_title):
    """标准化文章标题，移除空白并解码 HTML 实体。"""
    if not isinstance(raw_title, str):
        return raw_title
    text = unescape(raw_title)
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_TITLE_TRANS_TABLE)
    text = re.sub(r"-{2,}", "-", text)
    text = re.sub(r"'+", "'", text)
    text = " ".join(text.split())
    return text.strip()


def resolve_md_title(md_path: str) -> Tuple[str, str]:
    """Return (raw_title, normalized_title) preferring frontmatter title over filename."""
    filename_prefix = os.path.splitext(os.path.basename(md_path))[0]
    post_from_file = frontmatter.load(md_path)
    fm_title = post_from_file.metadata.get("title")
    raw_title = fm_title.strip() if isinstance(fm_title, str) and fm_title.strip() else filename_prefix
    return raw_title, normalize_title(raw_title)


async def __article_title_request(self, client: httpx.AsyncClient, page_num: int):
    resp = await client.get(
        self.url + f"wp-json/wp/v2/posts?page={page_num}&per_page=30"
    )
    ensure_wp_success(resp, "Require article lists")

    for article in resp.json():
        norm_title = normalize_title(article["title"]["rendered"])
        article_id = article["id"]
        if (
            norm_title not in self.title_dict["article"]
            or article_id > self.title_dict["article"][norm_title]
        ):
            self.title_dict["article"][norm_title] = article_id


async def get_all_articles(self, verbose) -> None:
    """
    获取所有的文章信息（带限流、超时、重试，保留原逻辑）
    """
    timeout = getattr(self, "timeout", DEFAULT_TIMEOUT)
    semaphore = asyncio.Semaphore(5)

    async def fetch_with_retry(page_num, retries=3):
        for attempt in range(retries):
            try:
                async with semaphore:
                    async with httpx.AsyncClient(timeout=timeout) as client:
                        await __article_title_request(self, client, page_num)
                        return
            except (httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RequestError, RuntimeError) as e:
                if attempt < retries - 1:
                    await asyncio.sleep(2 ** attempt)
                else:
                    print(f"请求失败: 第 {page_num} 页 - {e}")
                    raise

    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.get(self.url + "wp-json/wp/v2/posts?page=1&per_page=1")
        resp.raise_for_status()
        article_num = int(resp.headers["x-wp-total"])

    page_num = math.ceil(article_num / 30)
    tasks = [fetch_with_retry(page) for page in range(1, page_num + 1)]
    await asyncio.gather(*tasks)

    if verbose:
        print(f"Get article lists complete! 共获取 {article_num} 篇文章")
