#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""Progress manager for resumable bulk uploads."""

import json
import os
from datetime import datetime
from typing import Any, Dict, List


class ProgressManager:
    """进度管理器，保存上传进度并支持从中断点恢复。"""

    def __init__(
        self, progress_file: str, enabled: bool = True, verbose: bool = True
    ):
        self.progress_file = progress_file
        self.enabled = enabled
        self.verbose = verbose
        self._data: Dict[str, Any] = {}

        if self.enabled:
            self._load()

    def _load(self) -> None:
        if os.path.exists(self.progress_file):
            try:
                with open(self.progress_file, "r", encoding="utf-8") as f:
                    self._data = json.load(f)
                if self.verbose:
                    completed = len(self._data.get("completed", []))
                    total = self._data.get("total", 0)
                    current = self._data.get("current_index", 0)
                    print(
                        f"Loaded progress: {completed}/{total} completed, "
                        f"resuming from index {current}"
                    )
            except (json.JSONDecodeError, IOError) as e:
                if self.verbose:
                    print(f"Warning: Failed to load progress file: {e}. Starting fresh.")
                self._data = {}
        else:
            self._data = {}

    def load(self) -> Dict[str, Any]:
        return self._data

    def save(
        self,
        total: int,
        completed: List[str],
        failed: List[Dict[str, str]],
        current_index: int,
    ) -> None:
        if not self.enabled:
            return

        self._data.update(
            {
                "timestamp": datetime.now().isoformat(),
                "total": total,
                "completed": completed,
                "failed": failed,
                "current_index": current_index,
            }
        )

        try:
            parent_dir = os.path.dirname(os.path.abspath(self.progress_file))
            if parent_dir:
                os.makedirs(parent_dir, exist_ok=True)

            with open(self.progress_file, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)

            if self.verbose:
                print(f"Progress saved: {len(completed)}/{total} completed")
        except IOError as e:
            if self.verbose:
                print(f"Warning: Failed to save progress: {e}")

    def mark_completed(self, file_path: str) -> None:
        if not self.enabled:
            return
        completed = self._data.get("completed", [])
        if file_path not in completed:
            completed.append(file_path)
        self._data["completed"] = completed

    def mark_failed(self, file_path: str, error: str) -> None:
        if not self.enabled:
            return
        failed = self._data.get("failed", [])
        failed.append(
            {
                "file": file_path,
                "error": error,
                "timestamp": datetime.now().isoformat(),
            }
        )
        self._data["failed"] = failed

    def should_skip(self, file_path: str) -> bool:
        if not self.enabled:
            return False
        return file_path in self._data.get("completed", [])

    def get_resume_index(self) -> int:
        if not self.enabled:
            return 0
        return self._data.get("current_index", 0)

    def clear(self) -> None:
        if not self.enabled:
            return
        if os.path.exists(self.progress_file):
            try:
                os.remove(self.progress_file)
                if self.verbose:
                    print("Progress cleared: All uploads completed successfully!")
            except IOError as e:
                if self.verbose:
                    print(f"Warning: Failed to clear progress file: {e}")
