"""
Slack으로 논문 분석 결과를 Block Kit 메시지로 전송한다.
"""

import json
import logging
import os
from datetime import datetime

import requests

from .paper_analyzer import PaperAnalysis

logger = logging.getLogger(__name__)

SLACK_BLOCK_TEXT_LIMIT = 3000


def _truncate(text: str, limit: int = SLACK_BLOCK_TEXT_LIMIT) -> str:
    """Slack 블록 텍스트 길이 제한에 맞게 자른다."""
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _build_header_blocks(paper_count: int) -> list[dict]:
    """날짜와 논문 수를 포함한 헤더 블록."""
    today = datetime.now().strftime("%Y-%m-%d")
    return [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"Scholar Digest - {today}",
            },
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"오늘 *{paper_count}편*의 논문이 분석되었습니다.",
            },
        },
        {"type": "divider"},
    ]


def _build_paper_blocks(analysis: PaperAnalysis) -> list[dict]:
    """개별 논문의 분석 결과를 Slack 블록으로 변환한다."""
    blocks = []

    # 논문 제목 + 링크
    blocks.append(
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*<{analysis.url}|{analysis.title}>*",
            },
        }
    )

    # 슬라이드 요약
    blocks.append(
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": _truncate(analysis.slide_summary),
            },
        }
    )

    # 접기 가능한 리포트 (context 블록으로 간략히, 전체는 thread로)
    # Slack 기본 메시지에는 슬라이드 요약만 표시
    # 상세 리포트는 별도 메시지나 thread로 전송

    blocks.append({"type": "divider"})
    return blocks


def _split_blocks_into_messages(blocks: list[dict], max_blocks: int = 50) -> list[list[dict]]:
    """Slack의 블록 수 제한(50개)에 맞게 분할한다."""
    messages = []
    for i in range(0, len(blocks), max_blocks):
        messages.append(blocks[i : i + max_blocks])
    return messages


def send_to_slack(analyses: list[PaperAnalysis]) -> bool:
    """분석 결과를 Slack으로 전송한다."""
    webhook_url = os.environ.get("SLACK_WEBHOOK_URL")
    if not webhook_url:
        logger.error("SLACK_WEBHOOK_URL is not set.")
        return False

    if not analyses:
        logger.info("No analyses to send.")
        return True

    # 메인 메시지: 헤더 + 각 논문 슬라이드 요약
    blocks = _build_header_blocks(len(analyses))
    for analysis in analyses:
        blocks.extend(_build_paper_blocks(analysis))

    # 블록 수 제한 대응
    message_chunks = _split_blocks_into_messages(blocks)

    success = True
    for i, chunk in enumerate(message_chunks):
        payload = {"blocks": chunk}
        if i == 0:
            payload["text"] = f"Scholar Digest: {len(analyses)}편의 논문이 분석되었습니다."

        try:
            resp = requests.post(
                webhook_url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=10,
            )
            if resp.status_code != 200:
                logger.error(f"Slack webhook error ({resp.status_code}): {resp.text}")
                success = False
            else:
                logger.info(f"Slack message sent (chunk {i + 1}/{len(message_chunks)})")
        except requests.RequestException as e:
            logger.error(f"Failed to send Slack message: {e}")
            success = False

    # 상세 리포트를 별도 메시지로 전송
    for analysis in analyses:
        _send_report_message(webhook_url, analysis)

    return success


def _send_report_message(webhook_url: str, analysis: PaperAnalysis) -> None:
    """개별 논문의 상세 리뷰어 보고서를 별도 메시지로 전송한다."""
    report_blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"상세 리뷰: {analysis.title[:140]}",
            },
        },
    ]

    # 리포트를 3000자 단위로 분할
    report_text = analysis.report
    while report_text:
        chunk = report_text[:SLACK_BLOCK_TEXT_LIMIT]
        report_text = report_text[SLACK_BLOCK_TEXT_LIMIT:]
        report_blocks.append(
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": chunk,
                },
            }
        )

    report_blocks.append({"type": "divider"})

    try:
        resp = requests.post(
            webhook_url,
            json={
                "blocks": report_blocks,
                "text": f"상세 리뷰: {analysis.title}",
            },
            headers={"Content-Type": "application/json"},
            timeout=10,
        )
        if resp.status_code != 200:
            logger.error(f"Slack report error for '{analysis.title}': {resp.text}")
    except requests.RequestException as e:
        logger.error(f"Failed to send report for '{analysis.title}': {e}")
