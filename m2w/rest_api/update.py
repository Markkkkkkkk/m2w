#!/usr/bin/python3
# -*- coding: utf-8 -*-
# @Time    : 2023/2/17 17:35
# @Author  : Suzuran
# @FileName: update.py
# @Software: PyCharm

import os
import time
import frontmatter
import httpx

from m2w.markdown_utils import render_markdown
from .articleCategories import create_articleCategory
from .articles import normalize_title
from .shuoshuoCategories import create_custom_taxonomy_term
from .tags import create_tag
from .utils import DEFAULT_TIMEOUT, ensure_wp_success, lookup_taxonomy_id


def _update_article(self, md_path, post_metadata, last_update=False) -> None:
    """
    更新文章
    @param md_path: md文件路径
    @param post_metadata: 上传文件的元信息
    @return:
    """
    filename = os.path.basename(md_path)
    filename_prefix, filename_suffix = os.path.splitext(filename)

    try:
        assert filename_suffix == ".md", "Only files with suffix .md supported!"
    except AssertionError as e:
        print("Reminder from m2w: " + str(e))
        raise AssertionError

    # 1 通过frontmatter.load函数加载读取文档里的信息，包括元数据
    post_from_file = frontmatter.load(md_path)

    # 2 markdown库导入内容
    post_content_html = render_markdown(post_from_file.content).encode("utf-8")

    # 3 将本地post的元数据暂存到metadata副本中，避免污染后续文件
    metadata = post_metadata.copy()
    for key in metadata.keys():
        if key in post_from_file.metadata:
            metadata[key] = post_from_file.metadata[key]

    status = metadata["status"]
    post_type = metadata["postType"]

    # 删除文章: 接口删除太危险，保留原有安全策略直接返回
    if status == "delete":
        print("接口删除文章太危险，请登录wordpress后台手动删除说说/文章。")
        return

    # 4 更新tag和category的id信息
    tags = []
    categories = []
    for tag in metadata["tag"]:
        tag_id = lookup_taxonomy_id(self.tag_slug_dict, tag)
        if tag_id is None:
            tag_id = create_tag(self, tag)
        tags.append(tag_id)

    for category in metadata["category"]:
        if post_type == "shuoshuo":
            category_id = lookup_taxonomy_id(self.categories_dict["littleTalk"], category)
            if category_id is None:
                category_id = create_custom_taxonomy_term(self, "shuoshuo_category", category)
        else:
            category_id = lookup_taxonomy_id(self.categories_dict["article"], category)
            if category_id is None:
                category_id = create_articleCategory(self, category)
        categories.append(category_id)

    # 5 构造上传的请求内容（支持 frontmatter title / slug）
    fm_title = post_from_file.metadata.get("title")
    raw_title = fm_title.strip() if isinstance(fm_title, str) and fm_title.strip() else filename_prefix
    title_key = normalize_title(raw_title)

    post_data = {
        "title": raw_title,
        "content": str(post_content_html, encoding="utf-8"),
        "status": status,
        "categories": categories,
        "tags": tags,
    }
    if post_from_file.metadata.get("slug"):
        post_data["slug"] = str(post_from_file.metadata["slug"])

    if last_update:
        post_data["date"] = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time()))

    timeout = getattr(self, "timeout", DEFAULT_TIMEOUT)
    if post_type == "shuoshuo":
        resp = httpx.put(
            timeout=timeout,
            url=self.url + "wp-json/wp/v2/shuoshuo",
            headers=self.wp_header,
            json=post_data,
        )
    else:
        post_id = self.title_dict["article"][title_key]
        resp = httpx.post(
            timeout=timeout,
            url=self.url + f"wp-json/wp/v2/posts/{post_id}",
            headers=self.wp_header,
            json=post_data,
        )

    ensure_wp_success(resp, f"File {md_path} updated")
