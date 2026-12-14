"""Read subject material from the public Assistant_course GitHub library."""

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from http.client import HTTPException
import json
from pathlib import PurePosixPath
import re
import time
import urllib.error
import urllib.parse
import urllib.request

if __package__:
    from .skill_rules import SUBJECT_DIRS, SUBJECT_MODULES
else:
    from skill_rules import SUBJECT_DIRS, SUBJECT_MODULES

LIBRARY_RAW = "https://raw.githubusercontent.com/Lyric-zephyr/Assistant_course/main/"
LIBRARY_TREE = "https://api.github.com/repos/Lyric-zephyr/Assistant_course/git/trees/main?recursive=1"
GITHUB_ATTEMPTS = 3
GITHUB_READ_ERRORS = (OSError, ValueError, HTTPException)
EXAM_QUESTION_ROLES = ("Questions", "Questions_and_Solutions", "Questions_Recall")
PROBABILITY_LATER_CHAPTERS = {"08_Hypothesis_Testing", "09_ANOVA_and_Regression"}


def _score(text, keywords):
    text = text.casefold()
    return sum(min(6, text.count(word.casefold())) for word in keywords)


def _excerpts(text, keywords, limit):
    # Score non-overlapping windows, then restore reading order within each file.
    windows = [(offset, text[offset:offset + 1400]) for offset in range(0, len(text), 1400)]
    ranked = sorted(windows, key=lambda item: _score(item[1], keywords), reverse=True)
    selected, remaining = [], limit
    for offset, chunk in ranked:
        if remaining <= 0 or not _score(chunk, keywords):
            break
        selected.append((offset, chunk[:remaining]))
        remaining -= len(chunk)
    return "\n[…节选…]\n".join(chunk for _, chunk in sorted(selected))


def _material_rank(path, item, keywords, module=None):
    metadata = " ".join(str(item.get(key, "")) for key in ("title", "keywords", "preview"))
    score = _score(metadata, keywords)
    edition = re.search(r"Edition_(\d+)", str(path))
    return (bool(module and module in item.get("modules", [])),
            item.get("kind") == "exercise", bool(score),
            item.get("role") in ("Questions", "Questions_and_Solutions"),
            item.get("kind") == "cleaned_notes", item.get("kind") in ("textbook_section", "textbook_chapter"),
            "Non_Mathematics_A" in path.parts,
            score, "Community_Transcript" in str(path), int(edition[1]) if edition else 0)


def _module_key(subject, chapter):
    rule = SUBJECT_MODULES[subject].get(chapter)
    # The materials index uses lowercase module IDs.
    key = PurePosixPath(rule[0]).stem.lower() if rule else ""
    return key if key and "comprehensive" not in key else None


def _select_materials(records, keywords, module):
    eligible = [(path, item) for path, item in records.items()
                if item.get("kind") != "archive"
                and ("Probability_and_Statistics" not in PurePosixPath(path).parts
                     or PROBABILITY_LATER_CHAPTERS.isdisjoint(PurePosixPath(path).parts))
                and (not module or not item.get("modules") or module in item["modules"])]
    ranked = sorted(eligible, key=lambda record: _material_rank(
        PurePosixPath(str(record[0])), record[1], keywords, module), reverse=True)
    # Give each textbook section a turn before reading more parts of the same section.
    first, extra, seen = [], [], set()
    for record in ranked:
        item = record[1]
        group = ((item.get("volume"), item.get("chapter"), item.get("section"))
                 if item.get("kind") == "textbook_section" else str(record[0]))
        (extra if group in seen else first).append(record)
        seen.add(group)
    ordered = first + extra
    # Chapter practice also keeps a relevant whole-paper reference available.
    if module and any(item.get("kind") == "exercise" for _, item in ordered):
        paper = next((record for record in ordered if record[1].get("kind") == "past_paper"), None)
        if paper is not None:
            ordered.remove(paper)
            ordered.insert(1, paper)
    # Probability papers use the exam kind. Keep recent papers with answers
    # within the input budget, alongside the first relevant chapter exercise.
    exams = [record for record in ordered
             if record[1].get("kind") == "exam" and record[1].get("role") in EXAM_QUESTION_ROLES]
    if exams:
        def exam_rank(record):
            item = record[1]
            year = item.get("year")
            return (item["role"] == "Questions_and_Solutions" or bool(item.get("paired_paths")),
                    year if isinstance(year, int) else 0)

        recent = sorted(exams, key=exam_rank, reverse=True)[:2]
        start = int(bool(module and ordered[0][1].get("kind") == "exercise"))
        ordered = ordered[:start] + recent + [record for record in ordered[start:] if record not in recent]
    paired, included = [], set()
    for record in ordered:
        if str(record[0]) in included:
            continue
        paired.append(record)
        included.add(str(record[0]))
        # Read one matching answer counterpart next to its question; other answer
        # batches retain their normal rank instead of exhausting the entire budget.
        partners = record[1].get("paired_paths", [])
        if not isinstance(partners, list):
            continue
        for other in ranked:
            name = str(other[0]).replace("\\", "/")
            if str(other[0]) not in included and any(isinstance(partner, str) and
                    (name == partner or name.endswith("/" + partner)) for partner in partners):
                paired.append(other)
                included.add(str(other[0]))
                break
    return paired[:12]


def _module_outline(records, module):
    titles = dict.fromkeys(item["title"] for item in records.values()
                           if module and module in item.get("modules", [])
                           and item.get("kind") == "textbook_section" and item.get("title"))
    return ("【本模块教材目录（索引信息；下方实际读取的节选才是正文）】\n"
            + "\n".join(titles)[:2400] + "\n\n") if titles else ""


def _material_excerpt(path, text, item, keywords, limit, module):
    if {"Probability_and_Statistics", "Textbook", "07_Parameter_Estimation"}.issubset(PurePosixPath(path).parts):
        # The textbook's OCR may use several different dots between section numbers.
        text = re.split(r"(?m)^[ \t]*7[ \t]*[.．·][ \t]*3[ \t]+拓展例题", text, maxsplit=1)[0]
    if module and item.get("topic_spans"):
        if not isinstance(item["topic_spans"], list):
            return ""
        lines = text.splitlines()
        fragments = []
        for span in item["topic_spans"]:
            if not isinstance(span, dict) or module not in span.get("modules", []):
                continue
            interval = span.get("lines")
            if (not isinstance(interval, list) or len(interval) != 2
                    or not all(type(value) is int for value in interval)
                    or not 1 <= interval[0] <= interval[1] <= len(lines)):
                continue
            fragments.append(f"【原资料定位：{span.get('label', '')}】\n"
                             + "\n".join(lines[interval[0]-1:interval[1]]))
        if not fragments:
            return ""
        text = "\n\n".join(fragments)
    excerpt = _excerpts(text, keywords, limit)
    if not excerpt and item.get("kind") == "exam" and item.get("role") in EXAM_QUESTION_ROLES:
        # Some scanned papers preserve their question headings but damage topic words.
        excerpt = _excerpts(text, ("填空题", "选择题", "解答题", "计算题"), limit)
    # Explicit module metadata also covers synonyms and OCR-damaged keywords.
    return excerpt or (text[:limit] if module and module in item.get("modules", []) else "")


def _library_path(value, prefix, extensions=(".md", ".txt")):
    """Index entries may name only ordinary text files inside the requested subject/mode."""
    if (not isinstance(value, str) or not value.startswith(prefix + "/")
            or "\\" in value or ":" in value or any(ord(c) < 32 for c in value)
            or any(part in ("", ".", "..") for part in value.split("/"))):
        return False
    path = PurePosixPath(value)
    return ("Chapters" not in path.parts and path.suffix.lower() in extensions
            and path.name.lower() not in ("readme.md", "license.txt"))


@lru_cache(maxsize=32)
def _github_fetch(path, interval):
    # Small, bounded process-memory cache, refreshed every five minutes; no material files on disk.
    url = LIBRARY_TREE if path is None else LIBRARY_RAW + urllib.parse.quote(path, safe="/")
    request = urllib.request.Request(url, headers={"User-Agent": "CourseSkill/1.0 (public material reader)"})
    with urllib.request.urlopen(request, timeout=10) as response:
        if urllib.parse.urlparse(response.url).hostname not in ("raw.githubusercontent.com", "api.github.com"):
            raise ValueError("资料链接未返回 GitHub 正文，已跳过。")
        content_type = response.headers.get("Content-Type", "").lower()
        if "text/html" in content_type:
            raise ValueError("GitHub 返回网页而非资料正文，已跳过。")
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("单份在线资料超过 2 MB，已跳过。")
    return data.decode("utf-8-sig")


def _github_text(path):
    return _github_fetch(path, int(time.monotonic() // 300))


def _github_records(prefix):
    """Use a subject index first, the existing math manifest second, then GitHub's file tree."""
    for filename, key in (("index.json", "items"), ("manifest.json", "sources")):
        try:
            data = json.loads(_github_text(prefix + "/" + filename))
        except urllib.error.HTTPError as error:
            if error.code == 404:
                continue
            raise
        items = data.get(key) if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise ValueError(f"在线 {filename} 的 {key} 不是资料列表。")
        records = {}
        for item in items:
            if not isinstance(item, dict):
                continue
            path = item.get("path") if key == "items" else prefix + "/" + str(item.get("file", ""))
            if _library_path(path, prefix):
                records[path] = item
        if records:
            return records
    data = json.loads(_github_text(None))
    if not isinstance(data, dict) or data.get("truncated") or not isinstance(data.get("tree"), list):
        raise ValueError("GitHub 文件目录未完整返回。")
    return {item["path"]: {} for item in data["tree"] if isinstance(item, dict)
            and item.get("type") == "blob" and _library_path(item.get("path"), prefix)}


def load_course_materials(subject, mode, keywords, log=print, chapter=None):
    """Give each module up to three attempts to obtain relevant GitHub material."""
    prefix = ("Course" if mode == "总结知识点" else "Practice") + "/" + SUBJECT_DIRS[subject]
    module = _module_key(subject, chapter)
    for attempt in range(1, GITHUB_ATTEMPTS + 1):
        try:
            return _read_github_materials(prefix, keywords, module, log)
        except GITHUB_READ_ERRORS as error:
            if attempt == GITHUB_ATTEMPTS:
                log(f"GitHub 资料读取尝试 {GITHUB_ATTEMPTS} 次均失败（{error}）。")
                return ""
            log(f"GitHub 资料读取失败（第 {attempt}/{GITHUB_ATTEMPTS} 次），正在重试。")
            time.sleep(0.5 * attempt)


def _read_github_materials(prefix, keywords, module, log):
    records = _github_records(prefix)
    if not records:
        log(f"GitHub 上的 Assistant_course/{prefix} 暂无已上传的资料正文。")
        return ""
    candidates = _select_materials(records, keywords, module)
    indexed = any(item.get("kind") == "textbook_section" for _, item in candidates)
    limit = min(2600, 12000 // max(1, len(candidates))) if indexed else 2600

    def read(record):
        path, item = record
        try:
            return path, item, _material_excerpt(path, _github_text(path), item, keywords, limit, module), None
        except GITHUB_READ_ERRORS as error:
            return path, item, "", error

    parts, remaining, read_failure = [], 12000, None
    # Bounded parallel reads avoid serial network waits without fetching the whole library.
    with ThreadPoolExecutor(max_workers=4) as pool:
        for path, item, excerpt, error in pool.map(read, candidates):
            if error is not None and not (isinstance(error, urllib.error.HTTPError) and error.code == 404):
                read_failure = error
            if len(excerpt.strip()) < 80 or remaining <= 0 or len(parts) >= (12 if indexed else 7):
                continue
            excerpt = excerpt[:remaining]
            url = LIBRARY_RAW + urllib.parse.quote(path, safe="/")
            parts.append(f"【GitHub 实际读取：{path}；质量：{item.get('quality', '未校订文本')}】\n{url}\n{excerpt}")
            remaining -= len(excerpt)
    if parts:
        log(f"已从 GitHub Assistant_course/{prefix} 读取 {len(parts)} 份相关文本节选，无需下载资料包。")
    elif read_failure is not None:
        raise read_failure
    else:
        log(f"GitHub Assistant_course/{prefix} 未取得相关正文。")
    return _module_outline(records, module) + "\n\n".join(parts) if parts else ""
