"""
Scholar Digest Bot 메인 파이프라인.

Gmail → 논문 링크 추출 → PDF 다운로드 → Claude 분석 → Slack 전송
"""

import argparse
import logging
import shutil
import tempfile
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from .gmail_reader import PaperInfo, get_papers_from_gmail
from .paper_analyzer import PaperAnalysis, analyze_paper
from .paper_downloader import download_pdf
from .slack_notifier import send_to_slack

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def run(dry_run: bool = False, max_papers: int = 10) -> None:
    """메인 파이프라인 실행."""
    load_dotenv()

    # 1. Gmail에서 논문 목록 가져오기
    logger.info("Step 1: Fetching papers from Gmail...")
    papers = get_papers_from_gmail()

    if not papers:
        logger.info("No papers found. Exiting.")
        return

    papers = papers[:max_papers]
    logger.info(f"Processing {len(papers)} paper(s)...")

    if dry_run:
        logger.info("[DRY RUN] Papers found:")
        for i, p in enumerate(papers, 1):
            logger.info(f"  {i}. {p.title} — {p.url}")
        return

    # 2. PDF 다운로드 + Claude 분석
    client = anthropic.Anthropic()
    tmp_dir = tempfile.mkdtemp(prefix="scholar_digest_")
    analyses: list[PaperAnalysis] = []

    try:
        for i, paper in enumerate(papers, 1):
            logger.info(f"[{i}/{len(papers)}] Processing: {paper.title}")

            # PDF 다운로드
            pdf_path = download_pdf(paper.url, output_dir=tmp_dir)
            if not pdf_path:
                logger.warning(f"  Skipping (PDF download failed): {paper.title}")
                continue

            # Claude로 분석
            analysis = analyze_paper(client, paper.title, paper.url, pdf_path)
            if analysis:
                analyses.append(analysis)
            else:
                logger.warning(f"  Skipping (analysis failed): {paper.title}")

    finally:
        # 임시 디렉토리 정리
        shutil.rmtree(tmp_dir, ignore_errors=True)

    # 3. Slack 전송
    if analyses:
        logger.info(f"Step 3: Sending {len(analyses)} analysis result(s) to Slack...")
        success = send_to_slack(analyses)
        if success:
            logger.info("Done! All results sent to Slack.")
        else:
            logger.error("Some Slack messages failed to send.")
    else:
        logger.warning("No papers were successfully analyzed.")


def main():
    parser = argparse.ArgumentParser(description="Scholar Digest Bot")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only fetch and list papers without analysis or Slack notification",
    )
    parser.add_argument(
        "--max-papers",
        type=int,
        default=10,
        help="Maximum number of papers to process (default: 10)",
    )
    args = parser.parse_args()
    run(dry_run=args.dry_run, max_papers=args.max_papers)


if __name__ == "__main__":
    main()
