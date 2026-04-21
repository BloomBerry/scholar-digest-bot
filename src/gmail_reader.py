"""
Gmail API를 통해 Google Scholar digest 이메일을 읽고 논문 링크를 추출한다.
"""

import base64
import logging
import os
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

logger = logging.getLogger(__name__)


@dataclass
class PaperInfo:
    title: str
    url: str
    snippet: str = ""


def get_gmail_service():
    """OAuth2 refresh token을 사용하여 Gmail API 서비스를 생성한다."""
    creds = Credentials(
        token=None,
        refresh_token=os.environ["GMAIL_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["GMAIL_CLIENT_ID"],
        client_secret=os.environ["GMAIL_CLIENT_SECRET"],
        scopes=["https://www.googleapis.com/auth/gmail.readonly"],
    )
    creds.refresh(Request())
    return build("gmail", "v1", credentials=creds)


def fetch_scholar_emails(service, max_results: int = 5) -> list[dict]:
    """최근 Google Scholar digest 이메일을 가져온다."""
    query = 'from:scholaralerts-noreply@google.com subject:"new articles" newer_than:1d'
    results = (
        service.users()
        .messages()
        .list(userId="me", q=query, maxResults=max_results)
        .execute()
    )

    messages = results.get("messages", [])
    if not messages:
        logger.info("No Scholar digest emails found in the last 24 hours.")
        return []

    emails = []
    for msg_meta in messages:
        msg = (
            service.users()
            .messages()
            .get(userId="me", id=msg_meta["id"], format="full")
            .execute()
        )
        emails.append(msg)

    logger.info(f"Found {len(emails)} Scholar digest email(s).")
    return emails


def extract_html_body(message: dict) -> str:
    """Gmail 메시지에서 HTML body를 추출한다."""
    payload = message.get("payload", {})

    # 단일 파트 메시지
    if payload.get("mimeType") == "text/html":
        data = payload.get("body", {}).get("data", "")
        return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")

    # 멀티파트 메시지
    for part in payload.get("parts", []):
        if part.get("mimeType") == "text/html":
            data = part.get("body", {}).get("data", "")
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")

    return ""


def resolve_scholar_url(url: str) -> str:
    """Google Scholar redirect URL에서 실제 논문 URL을 추출한다."""
    parsed = urlparse(url)

    # scholar.google.com/scholar_url?url=... 형태
    if "scholar.google" in parsed.netloc:
        params = parse_qs(parsed.query)
        if "url" in params:
            return params["url"][0]

    # Google redirect: google.com/url?q=... 형태
    if "google.com" in parsed.netloc and parsed.path == "/url":
        params = parse_qs(parsed.query)
        if "q" in params:
            return params["q"][0]

    return url


def parse_papers_from_html(html: str) -> list[PaperInfo]:
    """Scholar digest HTML에서 논문 제목, 링크, 스니펫을 추출한다."""
    soup = BeautifulSoup(html, "html.parser")
    papers = []
    seen_urls = set()

    # Scholar alert 이메일의 논문 링크는 <a> 태그에 class="gse_alrt_title"로 마크업됨
    for link in soup.find_all("a", class_="gse_alrt_title"):
        title = link.get_text(strip=True)
        raw_url = link.get("href", "")
        url = resolve_scholar_url(raw_url)

        if not title or not url or url in seen_urls:
            continue

        # 스니펫 추출: 링크의 다음 형제 요소에서
        snippet = ""
        snippet_div = link.find_next("div", class_="gse_alrt_sni")
        if snippet_div:
            snippet = snippet_div.get_text(strip=True)

        seen_urls.add(url)
        papers.append(PaperInfo(title=title, url=url, snippet=snippet))

    # fallback: class가 없는 경우 일반적인 링크 패턴으로 추출
    if not papers:
        for link in soup.find_all("a", href=True):
            href = link.get("href", "")
            resolved = resolve_scholar_url(href)
            # arxiv, acl, openreview 등 학술 사이트 링크만 추출
            if any(
                domain in resolved
                for domain in ["arxiv.org", "openreview.net", "aclanthology.org", "semanticscholar.org"]
            ):
                title = link.get_text(strip=True)
                if title and resolved not in seen_urls:
                    seen_urls.add(resolved)
                    papers.append(PaperInfo(title=title, url=resolved))

    logger.info(f"Extracted {len(papers)} paper(s) from email.")
    return papers


def get_papers_from_gmail() -> list[PaperInfo]:
    """Gmail에서 Scholar digest를 읽고 논문 목록을 반환하는 메인 함수."""
    service = get_gmail_service()
    emails = fetch_scholar_emails(service)

    all_papers = []
    seen_urls = set()

    for email in emails:
        html = extract_html_body(email)
        if not html:
            continue
        papers = parse_papers_from_html(html)
        for paper in papers:
            if paper.url not in seen_urls:
                seen_urls.add(paper.url)
                all_papers.append(paper)

    logger.info(f"Total unique papers: {len(all_papers)}")
    return all_papers
