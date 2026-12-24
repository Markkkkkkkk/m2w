#!/usr/bin/python3
# -*- coding: utf-8 -*-
# @Time    : 2023/2/17 0:27
# @Author  : Suzuran
# @FileName: rest_api.py
# @Software: PyCharm

import asyncio
import base64

from .articleCategories import get_all_articleCategories
from .articles import get_all_articles, resolve_md_title
from .create import _create_article
from .rate_limiter import is_retryable_error
from .shuoshuo import get_all_shuoshuo
from .shuoshuoCategories import get_all_shuoshuoCategories
from .tags import get_all_tags
from .update import _update_article
from .utils import DEFAULT_TIMEOUT


class RestApi:
    def __init__(
        self,
        url: str,
        wp_username=None,
        wp_password=None,
        timeout=None,
        rate_limiter=None,
        progress_manager=None,
    ):
        self.url = url if url.endswith("/") else url + "/"
        self.wp_header = {
            "Authorization": "Basic "
            + base64.b64encode(f"{wp_username}:{wp_password}".encode()).decode("utf-8")
        }
        self.title_dict = {"article": {}, "littleTalk": {}}
        self.categories_dict = {"article": {}, "littleTalk": {}}
        self.tag_slug_dict = {}
        self.timeout = timeout or DEFAULT_TIMEOUT
        self.rate_limiter = rate_limiter
        self.progress_manager = progress_manager

    async def upload_article(
        self,
        md_message=None,
        post_metadata=None,
        verbose=True,
        force_upload=False,
        last_update=False,
    ):
        """
        自动判断更新还是创建
        @param last_update: 是否更新文章最后更新时间
        @param verbose: 是否输出控制台信息
        @param force_upload: 是否启用强制上传
        @param post_metadata: 上传文件的元信息
        @param md_message: 需要更新的md文件路径信息
        @return:
        """
        if self.rate_limiter and verbose:
            print(
                f"Rate limiter enabled: {self.rate_limiter.request_delay}s delay per request, "
                f"batch size {self.rate_limiter.batch_size}"
            )
        if self.progress_manager and verbose:
            print(f"Progress manager enabled: {self.progress_manager.progress_file}")

        # 更新现有文章与分类标签信息
        articles_async = asyncio.create_task(get_all_articles(self, verbose))
        little_talk_async = asyncio.create_task(get_all_shuoshuo(self, verbose))
        tags_async = asyncio.create_task(get_all_tags(self, verbose))
        article_categories_async = asyncio.create_task(get_all_articleCategories(self, verbose))
        little_talk_categories_async = asyncio.create_task(get_all_shuoshuoCategories(self, verbose))

        await article_categories_async
        await little_talk_categories_async
        await tags_async
        await articles_async
        await little_talk_async

        md_create = md_message["new"]
        md_update = md_message["legacy"]

        if verbose:
            if not force_upload:
                print("You don't want a force uploading. The existence of the post would be checked.")
            else:
                print("You want a force uploading? Great!")

        all_tasks = []
        for f in sorted(md_create["article"]):
            all_tasks.append(("article", "create", f))
        for f in sorted(md_create["littleTalk"]):
            all_tasks.append(("littleTalk", "create", f))
        for f in sorted(md_update["article"]):
            all_tasks.append(("article", "update", f))
        for f in sorted(md_update["littleTalk"]):
            all_tasks.append(("littleTalk", "update", f))

        total_files = len(all_tasks)
        if total_files == 0:
            return

        batch_size = self.rate_limiter.batch_size if self.rate_limiter else total_files
        completed_files = list(self.progress_manager.load().get("completed", [])) if self.progress_manager else []

        for batch_start in range(0, total_files, batch_size):
            batch_end = min(batch_start + batch_size, total_files)
            current_batch = all_tasks[batch_start:batch_end]

            if verbose and self.rate_limiter and total_files > batch_size:
                batch_num = batch_start // batch_size + 1
                total_batches = (total_files + batch_size - 1) // batch_size
                print(f"\n[Batch {batch_num}/{total_batches}] Processing files {batch_start + 1}-{batch_end}...")

            for i, (kind, operation, md_file) in enumerate(current_batch):
                global_index = batch_start + i

                if self.progress_manager and self.progress_manager.should_skip(md_file):
                    if verbose:
                        print(f"  [{global_index + 1}/{total_files}] Skipping {md_file} (already uploaded)")
                    continue

                if self.rate_limiter:
                    await self.rate_limiter.wait_before_request(i)

                _, norm_title = resolve_md_title(md_file)
                try:
                    await self._execute_with_retry(
                        kind=kind,
                        operation=operation,
                        md_file=md_file,
                        norm_title=norm_title,
                        post_metadata=post_metadata,
                        verbose=verbose,
                        force_upload=force_upload,
                        last_update=last_update,
                    )
                    if self.progress_manager and total_files > 1:
                        self.progress_manager.mark_completed(md_file)
                        if md_file not in completed_files:
                            completed_files.append(md_file)
                        self.progress_manager.save(
                            total=total_files,
                            completed=completed_files,
                            failed=[],
                            current_index=global_index + 1,
                        )
                except Exception as e:
                    if self.progress_manager and total_files > 1:
                        self.progress_manager.mark_failed(md_file, str(e))
                        self.progress_manager.save(
                            total=total_files,
                            completed=completed_files,
                            failed=self.progress_manager.load().get("failed", []),
                            current_index=global_index,
                        )
                    raise

            if self.rate_limiter and batch_end < total_files:
                if verbose:
                    print(f"Batch completed. Pausing for {self.rate_limiter.batch_delay}s before next batch...")
                await asyncio.sleep(self.rate_limiter.batch_delay)

        if self.progress_manager:
            self.progress_manager.clear()

    async def _execute_with_retry(
        self,
        kind: str,
        operation: str,
        md_file: str,
        norm_title: str,
        post_metadata,
        verbose: bool,
        force_upload: bool,
        last_update: bool,
    ) -> None:
        retry_count = 0
        max_retries = self.rate_limiter.max_429_retries if self.rate_limiter else 0
        title_map = self.title_dict[kind]
        label = "article" if kind == "article" else "littleTalk"

        while True:
            try:
                if operation == "create":
                    if not force_upload:
                        if norm_title in title_map:
                            if verbose:
                                print(f"Warning: The {label} post {md_file} is existed in your WordPress site. Ignore uploading!")
                            return
                        if verbose:
                            print(f"The {label} post {md_file} is exactly a new one in your WordPress site! Try uploading...")
                        _create_article(self, md_path=md_file, post_metadata=post_metadata)
                        if verbose:
                            print(f"The {label} post {md_file} uploads successful!")
                    else:
                        print(f"The {label} post {md_file} is updating")
                        if norm_title in title_map:
                            _update_article(
                                self,
                                md_path=md_file,
                                post_metadata=post_metadata,
                                last_update=last_update,
                            )
                        else:
                            _create_article(self, md_path=md_file, post_metadata=post_metadata)
                        print(f"The {label} post {md_file} uploads successful!")
                else:
                    if norm_title in title_map:
                        _update_article(self, md_path=md_file, post_metadata=post_metadata)
                        if verbose:
                            print(f"The {label} post {md_file} updates successful!")
                    else:
                        # 保持原有行为：之前删除过或尚未发布的文章，在 create 内部判断删除状态
                        _create_article(self, md_path=md_file, post_metadata=post_metadata)
                        if verbose:
                            print(f"The {label} post {md_file} updates successful!")
                return
            except Exception as e:
                if self.rate_limiter and is_retryable_error(e):
                    retry_count += 1
                    if retry_count > max_retries:
                        raise
                    reason = str(e).splitlines()[0][:80]
                    if not await self.rate_limiter.handle_retry(retry_count, reason=reason):
                        raise
                else:
                    raise
