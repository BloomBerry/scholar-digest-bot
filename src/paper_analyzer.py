"""
Claude API를 사용하여 논문 PDF를 리뷰어 관점에서 분석한다.
"""

import base64
import logging
from dataclasses import dataclass
from pathlib import Path

import anthropic

from .reviewer_prompts import REPORT_PROMPT, SLIDE_PROMPT

logger = logging.getLogger(__name__)

MAX_PDF_SIZE_MB = 30  # Claude API PDF 크기 제한


@dataclass
class PaperAnalysis:
    title: str
    url: str
    slide_summary: str
    report: str


def _encode_pdf(filepath: Path) -> str:
    """PDF 파일을 base64로 인코딩한다."""
    content = filepath.read_bytes()
    size_mb = len(content) / (1024 * 1024)
    if size_mb > MAX_PDF_SIZE_MB:
        raise ValueError(f"PDF too large: {size_mb:.1f}MB (max {MAX_PDF_SIZE_MB}MB)")
    return base64.standard_b64encode(content).decode("utf-8")


def _call_claude_with_pdf(client: anthropic.Anthropic, pdf_base64: str, prompt: str) -> str:
    """Claude API에 PDF와 프롬프트를 전송하고 응답을 받는다."""
    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=4096,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "document",
                        "source": {
                            "type": "base64",
                            "media_type": "application/pdf",
                            "data": pdf_base64,
                        },
                    },
                    {
                        "type": "text",
                        "text": prompt,
                    },
                ],
            }
        ],
    )
    return message.content[0].text


def analyze_paper(
    client: anthropic.Anthropic,
    title: str,
    url: str,
    pdf_path: Path,
) -> PaperAnalysis | None:
    """논문 PDF를 분석하여 슬라이드 요약과 리뷰어 보고서를 생성한다."""
    try:
        logger.info(f"Analyzing paper: {title}")
        pdf_base64 = _encode_pdf(pdf_path)

        slide_summary = _call_claude_with_pdf(client, pdf_base64, SLIDE_PROMPT)
        logger.info(f"  Slide summary generated ({len(slide_summary)} chars)")

        report = _call_claude_with_pdf(client, pdf_base64, REPORT_PROMPT)
        logger.info(f"  Report generated ({len(report)} chars)")

        return PaperAnalysis(
            title=title,
            url=url,
            slide_summary=slide_summary,
            report=report,
        )

    except anthropic.APIError as e:
        logger.error(f"Claude API error for '{title}': {e}")
        return None
    except ValueError as e:
        logger.error(f"PDF processing error for '{title}': {e}")
        return None
