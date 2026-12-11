import hmac
import hashlib
import subprocess
from fastapi import APIRouter, Request, HTTPException
from .settings import get_settings

router = APIRouter()
settings = get_settings()


def verify_signature(payload: bytes, signature: str):
    if not settings.GITHUB_WEBHOOK_SECRET.strip() or not signature.isascii():
        return False
    expected = "sha256=" + hmac.new(
        settings.GITHUB_WEBHOOK_SECRET.encode(), payload, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


@router.post("/deploy")
async def github_deploy(request: Request):
    if not settings.GITHUB_WEBHOOK_SECRET.strip():
        raise HTTPException(status_code=503, detail="GitHub webhook not configured")
    body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256")

    if not signature or not verify_signature(body, signature):
        raise HTTPException(status_code=401, detail="Invalid signature")

    if request.headers.get("X-GitHub-Event") != "push":
        return {"status": "ignored"}
    payload = await request.json()

    repo = payload.get("repository", {}).get("full_name")
    ref = payload.get("ref", "")

    if repo not in settings.GITHUB_ALLOWED_REPOS:
        raise HTTPException(status_code=403, detail="Repo not allowed")

    namespace = {"branch": "heads", "tag": "tags"}.get(settings.DEPLOY_REF_TYPE)
    if not namespace or not settings.DEPLOY_BRANCH:
        raise HTTPException(status_code=503, detail="Invalid deployment ref configuration")
    if payload.get("deleted") or ref != f"refs/{namespace}/{settings.DEPLOY_BRANCH}":
        return {"status": "ignored"}

    subprocess.Popen([settings.DEPLOY_SCRIPT])

    return {"status": "deployment triggered"}
