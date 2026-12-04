
import os
import json
import secrets
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, HTMLResponse

from google_auth_oauthlib.flow import Flow


load_dotenv()

router = APIRouter()

BASE_DIR = Path(__file__).resolve().parent

TOKEN_FILE = BASE_DIR / "token.json"
STATE_FILE = BASE_DIR / ".oauth_state.json"

CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")

REDIRECT_URI = os.getenv(
    "GOOGLE_REDIRECT_URI",
    "http://localhost:8000/oauth/callback"
)

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.modify",
]


def create_flow(state=None, code_verifier=None):
    if not CLIENT_ID or not CLIENT_SECRET:
        raise RuntimeError("OAuth credentials not found in .env")

    client_config = {
        "web": {
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [REDIRECT_URI],
        }
    }

    flow = Flow.from_client_config(
        client_config,
        scopes=SCOPES,
        state=state,
        code_verifier=code_verifier,
        autogenerate_code_verifier=(code_verifier is None)
    )

    flow.redirect_uri = REDIRECT_URI

    return flow


@router.get("/oauth/login")
async def oauth_login():
    flow = create_flow()

    authorization_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent"
    )

    # Сохраняем оба значения для callback
    oauth_data = {
        "state": state,
        "code_verifier": flow.code_verifier
    }

    STATE_FILE.write_text(
        json.dumps(oauth_data),
        encoding="utf-8"
    )

    return RedirectResponse(authorization_url)


@router.get("/oauth/callback")
async def oauth_callback(request: Request):
    code = request.query_params.get("code")
    state = request.query_params.get("state")
    error = request.query_params.get("error")

    if error:
        raise HTTPException(
            status_code=400,
            detail=f"Google OAuth error: {error}"
        )

    if not code or not state:
        raise HTTPException(
            status_code=400,
            detail="Google did not return code or state"
        )

    if not STATE_FILE.exists():
        raise HTTPException(
            status_code=400,
            detail="OAuth state not found. Start authorization again."
        )

    oauth_data = json.loads(
        STATE_FILE.read_text(encoding="utf-8")
    )

    saved_state = oauth_data["state"]
    code_verifier = oauth_data["code_verifier"]

    if not secrets.compare_digest(state, saved_state):
        raise HTTPException(
            status_code=400,
            detail="OAuth state mismatch"
        )

    # Восстанавливаем Flow с исходным code_verifier
    flow = create_flow(
        state=state,
        code_verifier=code_verifier
    )

    try:
        flow.fetch_token(code=code)

        credentials = flow.credentials

        TOKEN_FILE.write_text(
            credentials.to_json(),
            encoding="utf-8"
        )

        STATE_FILE.unlink(missing_ok=True)

        return HTMLResponse("""
            <h2>Google OAuth успешно завершён!</h2>
            <p>Access token и refresh token сохранены локально.</p>
            <p>Теперь можно закрыть эту страницу.</p>
        """)

    except Exception as exc:
        print(
            f"[OAUTH ERROR] {type(exc).__name__}: {exc}"
        )

        raise HTTPException(
            status_code=500,
            detail=f"Не удалось получить OAuth token: {exc}"
        )
