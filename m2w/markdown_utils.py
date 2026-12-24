#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""Shared Markdown-to-HTML renderer with all enabled extensions."""

import markdown
from markdown.extensions.fenced_code import FencedCodeExtension
from markdown.extensions.tables import TableExtension
from markdown.extensions.admonition import AdmonitionExtension  # noqa: F401
from pymdownx.tilde import DeleteSubExtension
from markdown_gfm_admonition import GfmAdmonitionExtension
from m2w.math import MathExtension


def render_markdown(content: str) -> str:
    """Render Markdown content to HTML with tables, strikethrough, math, and GFM admonitions."""
    return markdown.markdown(
        content,
        extensions=[
            FencedCodeExtension(),
            TableExtension(),
            DeleteSubExtension(subscript=False),
            MathExtension(),
            GfmAdmonitionExtension(),
        ],
    )
