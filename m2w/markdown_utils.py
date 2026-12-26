#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""Shared Markdown-to-HTML renderer with all enabled extensions."""

import re
import markdown
from markdown.extensions.sane_lists import SaneListExtension
from markdown.extensions.tables import TableExtension
from markdown.extensions.md_in_html import MarkdownInHtmlExtension
from markdown.extensions.admonition import AdmonitionExtension  # noqa: F401
from pymdownx.highlight import HighlightExtension
from pymdownx.superfences import SuperFencesCodeExtension
from pymdownx.tilde import DeleteSubExtension
from markdown_gfm_admonition import GfmAdmonitionExtension
from m2w.math import MathExtension

# Exact languages & aliases bundled in Argon 1.3.5 highlight.js (+ mermaid handled by theme JS)
ARGON_HLJS_LANGS = {
    'apache', 'apacheconf', 'atom', 'bash', 'c', 'c#', 'c++', 'cc', 'cjs',
    'coffee', 'coffeescript', 'console', 'cpp', 'cs', 'csharp', 'cson', 'css',
    'cxx', 'diff', 'gemspec', 'go', 'golang', 'gyp', 'h', 'h++', 'hh', 'hpp',
    'html', 'http', 'https', 'hxx', 'iced', 'ini', 'ipython', 'irb', 'java',
    'javascript', 'js', 'json', 'jsp', 'jsx', 'kotlin', 'kt', 'less', 'lua',
    'mak', 'makefile', 'markdown', 'md', 'mermaid', 'mjs', 'mk', 'mkd',
    'mkdown', 'mm', 'nginx', 'nginxconf', 'obj-c', 'obj-c++', 'objc',
    'objective-c++', 'objectivec', 'patch', 'perl', 'php', 'php-template',
    'php3', 'php4', 'php5', 'php6', 'php7', 'php8', 'pl', 'plaintext', 'plist',
    'pm', 'podspec', 'properties', 'py', 'pycon', 'python', 'python-repl',
    'rb', 'rs', 'rss', 'ruby', 'rust', 'scss', 'sh', 'shell', 'sql', 'svg',
    'swift', 'text', 'thor', 'toml', 'ts', 'txt', 'typescript', 'wsf', 'xhtml',
    'xjb', 'xml', 'xsd', 'xsl', 'yaml', 'yml', 'zsh',
}

LANG_FALLBACK_MAP = {
    'powershell': 'bash',
    'ps1': 'bash',
    'pwsh': 'bash',
    'cmd': 'bash',
    'bat': 'bash',
    'dos': 'bash',
    'dockerfile': 'bash',
    'docker': 'bash',
    'scala': 'java',
    'jav': 'java',
    'groovy': 'java',
    'tex': 'plaintext',
    'latex': 'plaintext',
    'log': 'plaintext',
    'csv': 'plaintext',
    'conf': 'ini',
    'cfg': 'ini',
    'env': 'properties',
}


def normalize_fence_lang(info: str) -> str:
    """Map fence language tags unsupported by Argon highlight.js to compatible equivalents."""
    stripped = info.strip()
    if not stripped:
        return info
    parts = stripped.split(None, 1)
    lang_low = parts[0].lower()
    if lang_low in ARGON_HLJS_LANGS:
        return info
    mapped = LANG_FALLBACK_MAP.get(lang_low, 'plaintext')
    return mapped + ((' ' + parts[1]) if len(parts) > 1 else '')


def preprocess_markdown(content: str) -> str:
    """Normalize CommonMark/Typora constructs for Python-Markdown + SuperFences."""
    lines = content.splitlines()
    out = []
    in_fence = False
    fence_bq = ''
    fence_char = ''
    fence_len = 0
    fence_indent_delta = 0

    # Stack of active list levels: (src_indent, src_content_col, target_level)
    list_stack = []

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]

        if in_fence:
            if fence_bq:
                m_bq = re.match(r'^((?:>[ \t]*)+)(.*)$', line)
                if m_bq:
                    _, rest = m_bq.groups()
                    if re.match(rf'^[ \t]*{re.escape(fence_char)}{{{fence_len},}}\s*$', rest):
                        out.append(line)
                        in_fence = False
                        fence_bq = ''
                        if i + 1 < n:
                            nxt = lines[i + 1]
                            m_nbq = re.match(r'^((?:>[ \t]*)+)(.*)$', nxt)
                            if m_nbq and m_nbq.group(2).strip() != '':
                                out.append(m_nbq.group(1).rstrip())
                        i += 1
                        continue
                out.append(line)
                i += 1
                continue

            stripped_l = line.lstrip(' \t')
            is_close = bool(re.match(rf'^{re.escape(fence_char)}{{{fence_len},}}\s*$', stripped_l))
            if fence_indent_delta > 0 and (line.strip() != '' or is_close):
                out.append((' ' * fence_indent_delta) + line)
            elif fence_indent_delta < 0:
                exp = line.expandtabs(4)
                trim = min(-fence_indent_delta, len(exp) - len(exp.lstrip(' ')))
                out.append(exp[trim:])
            else:
                out.append(line)

            if is_close:
                in_fence = False
                fence_indent_delta = 0
                if i + 1 < n and lines[i + 1].strip() != '':
                    out.append('')
            i += 1
            continue

        # 0. Enable markdown parsing inside <details> tags (for md_in_html)
        if re.match(r'^[ \t]*<details(?:\s+[^>]*)?>\s*$', line, re.I) and 'markdown=' not in line.lower():
            out.append(re.sub(r'<details\b', '<details markdown="1"', line, count=1, flags=re.I))
            i += 1
            continue

        # 1. Opening fence inside a blockquote (e.g. "> ```powershell")
        m_bqf = re.match(r'^((?:>[ \t]*)+)([ \t]*)(`{3,}|~{3,})([^\r\n]*)$', line)
        if m_bqf:
            bq_p, lead, fseq, info = m_bqf.groups()
            if fseq not in info:
                if out:
                    prev = out[-1]
                    m_pbq = re.match(r'^((?:>[ \t]*)+)(.*)$', prev)
                    if m_pbq and m_pbq.group(2).strip() != '':
                        out.append(bq_p.rstrip())
                out.append(f'{bq_p}{lead}{fseq}{normalize_fence_lang(info)}')
                in_fence = True
                fence_bq = bq_p
                fence_char = fseq[0]
                fence_len = len(fseq)
                i += 1
                continue

        # 2. Opening fence on the same line as a list marker, e.g. "* ```java"
        m_lf = re.match(r'^([ \t]*)([*+-]|\d+\.)([ \t]+)(`{3,}|~{3,})([^\r\n]*)$', line)
        if m_lf:
            lead, marker, sp, fseq, info = m_lf.groups()
            if fseq not in info:
                lead_len = len(lead.expandtabs(4))
                while list_stack and list_stack[-1][0] >= lead_len:
                    list_stack.pop()
                target_level = len(list_stack) + 1
                src_content_col = lead_len + len(marker) + len(sp.expandtabs(4))
                list_stack.append((lead_len, src_content_col, target_level))

                target_marker_indent = 4 * (target_level - 1)
                target_content_indent = 4 * target_level

                body_indent = 0
                if i + 1 < n:
                    exp_next = lines[i + 1].expandtabs(4)
                    body_indent = len(exp_next) - len(exp_next.lstrip(' '))

                out.append((' ' * target_marker_indent) + f'{marker} <!-- -->')
                out.append('')
                out.append((' ' * target_content_indent) + fseq + normalize_fence_lang(info))
                fence_indent_delta = target_content_indent - body_indent
                in_fence = True
                fence_bq = ''
                fence_char = fseq[0]
                fence_len = len(fseq)
                i += 1
                continue

        # 3. Opening fence on its own line (top-level or nested inside a list)
        m_f = re.match(r'^([ \t]*)(`{3,}|~{3,})([^\r\n]*)$', line)
        if m_f:
            lead, fseq, info = m_f.groups()
            if fseq in info:
                out.append(line)
                i += 1
                continue

            norm_info = normalize_fence_lang(info)
            lead_len = len(lead.expandtabs(4))
            if out and out[-1].strip() != '':
                out.append('')

            if list_stack and lead_len >= 1:
                while len(list_stack) > 1 and list_stack[-1][1] > lead_len:
                    list_stack.pop()
                target_content_indent = 4 * list_stack[-1][2]
                fence_indent_delta = target_content_indent - lead_len
                out.append((' ' * target_content_indent) + fseq + norm_info)
            else:
                if lead_len == 0:
                    list_stack.clear()
                if 1 <= lead_len <= 3:
                    fence_indent_delta = 0
                    out.append(fseq + norm_info)
                else:
                    fence_indent_delta = 0
                    out.append(lead + fseq + norm_info)

            in_fence = True
            fence_bq = ''
            fence_char = fseq[0]
            fence_len = len(fseq)
            i += 1
            continue

        # 4. List items (optionally inside blockquote "> ")
        m_list = re.match(r'^((?:>[ \t]*)*)([ \t]*)(?:([*+-])|(\d+)\.)([ \t]+)\S', line)
        if m_list:
            bq_prefix, indent, u_mark, ord_num, sp = m_list.groups()
            indent_len = len(indent.expandtabs(4))
            is_reasonable_list_num = (u_mark is not None) or (ord_num is not None and 1 <= int(ord_num) <= 99)

            inserted_blank = False
            if out and is_reasonable_list_num:
                prev = out[-1]
                prev_after_bq = (
                    prev[len(bq_prefix):]
                    if bq_prefix and prev.startswith(bq_prefix)
                    else (prev if not bq_prefix else None)
                )
                if prev_after_bq is not None and prev_after_bq.strip() != '':
                    prev_is_list = bool(re.match(r'^[ \t]*(?:[*+-]|\d+\.)[ \t]+', prev_after_bq))
                    prev_is_heading = bool(re.match(r'^[ \t]*#{1,6}\s', prev_after_bq))
                    prev_is_admon = bool(
                        re.match(r'^\s*\[!(?:NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$', prev_after_bq, re.I)
                    )
                    if not prev_is_list and not prev_is_heading and not prev_is_admon:
                        out.append(bq_prefix.rstrip() if bq_prefix else '')
                        inserted_blank = True

            if not bq_prefix:
                popped_deeper = False
                while list_stack and list_stack[-1][0] >= indent_len:
                    popped = list_stack.pop()
                    if popped[0] > indent_len:
                        popped_deeper = True
                if popped_deeper and not inserted_blank and out and out[-1].strip() != '':
                    out.append('')

                target_level = len(list_stack) + 1
                marker_len = len(u_mark) if u_mark else (len(ord_num) + 1)
                src_content_col = indent_len + marker_len + len(sp.expandtabs(4))
                list_stack.append((indent_len, src_content_col, target_level))
                target_marker_indent = 4 * (target_level - 1)
                out.append((' ' * target_marker_indent) + line[len(indent):])
            else:
                out.append(line)
            i += 1
            continue

        # 5. Indented continuation or top-level reset
        if list_stack and line.strip() != '':
            if line[0].isspace():
                lead_len = len(line.expandtabs(4)) - len(line.expandtabs(4).lstrip(' '))
                while len(list_stack) > 1 and list_stack[-1][1] > lead_len:
                    list_stack.pop()
                target_content_indent = 4 * list_stack[-1][2]
                src_content_col = list_stack[-1][1]
                delta = target_content_indent - src_content_col
                if delta > 0:
                    out.append((' ' * delta) + line)
                else:
                    out.append(line)
                i += 1
                continue
            else:
                list_stack.clear()

        out.append(line)
        i += 1

    return '\n'.join(out)


def render_markdown(content: str) -> str:
    """Render Markdown content to HTML with tables, strikethrough, math, and GFM admonitions."""
    normalized = preprocess_markdown(content)
    return markdown.markdown(
        normalized,
        extensions=[
            HighlightExtension(use_pygments=False, css_class=''),
            SuperFencesCodeExtension(),
            SaneListExtension(),
            TableExtension(),
            MarkdownInHtmlExtension(),
            DeleteSubExtension(subscript=False),
            MathExtension(),
            GfmAdmonitionExtension(),
        ],
    )
