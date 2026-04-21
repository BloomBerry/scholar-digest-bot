"""
논문 URL로부터 PDF를 다운로드한다.
arxiv, OpenReview, ACL Anthology 등 주요 사이트 지원.
"""

import logging
import re
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import requests

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) ScholarDigestBot/1.0"
}
TIMEOUT = 30


def url_to_pdf_url(url: str) -> str | None:
    """논문 URL을 PDF 다운로드 URL로 변환한다."""
    parsed = urlparse(url)

    # arxiv: abs/2401.12345 → pdf/2401.12345.pdf
    if "arxiv.org" in parsed.netloc:
        # 이미 PDF URL인 경우
        if "/pdf/" in parsed.path:
            pdf_url = url
            if not pdf_url.endswith(".pdf"):
                pdf_url += ".pdf"
            return pdf_url
        # abs → pdf 변환
        match = re.search(r"/abs/(\d+\.\d+)", parsed.path)
        if match:
            return f"https://arxiv.org/pdf/{match.group(1)}.pdf"
        # 구 형식: /abs/cs/0601001
        match = re.search(r"/abs/(.+)", parsed.path)
        if match:
            return f"https://arxiv.org/pdf/{match.group(1)}.pdf"

    # OpenReview
    if "openreview.net" in parsed.netloc:
        if "forum" in parsed.path:
            forum_id = parsed.query.split("id=")[-1] if "id=" in parsed.query else None
            if forum_id:
                return f"https://openreview.net/pdf?id={forum_id}"

    # ACL Anthology: 이미 PDF 링크인 경우 그대로
    if "aclanthology.org" in parsed.netloc:
        if parsed.path.endswith(".pdf"):
            return url
        # /2024.acl-long.1/ → /2024.acl-long.1.pdf
        clean_path = parsed.path.rstrip("/")
        return f"https://aclanthology.org{clean_path}.pdf"

    # 기타: URL 자체가 PDF인 경우
    if parsed.path.endswith(".pdf"):
        return url

    return None


def download_pdf(url: str, output_dir: str | None = None) -> Path | None:
    """PDF를 다운로드하여 파일 경로를 반환한다. 실패 시 None."""
    pdf_url = url_to_pdf_url(url)
    if not pdf_url:
        logger.warning(f"Cannot determine PDF URL for: {url}")
        return None

    try:
        logger.info(f"Downloading PDF: {pdf_url}")
        response = requests.get(pdf_url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
        response.raise_for_status()

        content_type = response.headers.get("Content-Type", "")
        if "pdf" not in content_type and not response.content[:5] == b"%PDF-":
            logger.warning(f"Response is not a PDF (Content-Type: {content_type}): {pdf_url}")
            return None

        if output_dir:
            dir_path = Path(output_dir)
        else:
            dir_path = Path(tempfile.mkdtemp(prefix="scholar_digest_"))

        # 파일명 생성: arxiv ID 또는 URL 해시
        filename = _extract_filename(pdf_url)
        filepath = dir_path / filename

        filepath.write_bytes(response.content)
        logger.info(f"Downloaded: {filepath} ({len(response.content) / 1024:.0f} KB)")
        return filepath

    except requests.RequestException as e:
        logger.error(f"Failed to download PDF from {pdf_url}: {e}")
        return None


def _extract_filename(pdf_url: str) -> str:
    """PDF URL에서 적절한 파일명을 추출한다."""
    parsed = urlparse(pdf_url)

    # arxiv: 2401.12345.pdf
    match = re.search(r"(\d+\.\d+)(v\d+)?\.pdf", parsed.path)
    if match:
        return f"{match.group(1)}.pdf"

    # 일반: URL 경로의 마지막 부분
    path_parts = parsed.path.strip("/").split("/")
    if path_parts and path_parts[-1].endswith(".pdf"):
        return path_parts[-1]

    # fallback: 해시
    import hashlib
    url_hash = hashlib.md5(pdf_url.encode()).hexdigest()[:12]
    return f"paper_{url_hash}.pdf"
