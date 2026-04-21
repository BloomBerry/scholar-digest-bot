"""
Gmail OAuth2 초기 설정 스크립트.
로컬에서 1회 실행하여 refresh token을 획득한다.

사전 준비:
1. Google Cloud Console에서 프로젝트 생성
2. Gmail API 활성화
3. OAuth 2.0 클라이언트 ID 생성 (Desktop app)
4. credentials.json 다운로드하여 이 파일과 같은 디렉토리에 배치

실행:
  python setup_oauth.py

결과로 출력되는 refresh_token을 .env 파일 또는 GitHub Secret에 저장.
"""

import json
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
CREDENTIALS_FILE = Path(__file__).parent / "credentials.json"


def main():
    if not CREDENTIALS_FILE.exists():
        print(f"Error: {CREDENTIALS_FILE} not found.")
        print("Download it from Google Cloud Console > APIs & Services > Credentials")
        return

    flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_FILE), SCOPES)
    creds = flow.run_local_server(port=0)

    print("\n=== OAuth Setup Complete ===")
    print(f"Refresh Token: {creds.refresh_token}")
    print(f"Client ID:     {creds.client_id}")
    print(f"Client Secret: {creds.client_secret}")
    print("\nAdd these to your .env file or GitHub Secrets:")
    print(f"  GMAIL_REFRESH_TOKEN={creds.refresh_token}")
    print(f"  GMAIL_CLIENT_ID={creds.client_id}")
    print(f"  GMAIL_CLIENT_SECRET={creds.client_secret}")


if __name__ == "__main__":
    main()
