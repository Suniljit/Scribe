from fastapi import APIRouter
from pydantic import BaseModel

from app import hugging_face
from app.hugging_face import KeySource

router = APIRouter(prefix="/api/hugging-face", tags=["hugging-face"])


class TokenView(BaseModel):
    """What the UI may see. The token itself is write-only."""

    source: KeySource | None


class TokenUpdate(BaseModel):
    # An empty string forgets the saved token.
    token: str


class TokenCheck(BaseModel):
    problem: str | None


@router.get("/token", response_model=TokenView)
def get_token() -> TokenView:
    return TokenView(source=hugging_face.token_source())


@router.put("/token", response_model=TokenView)
def update_token(body: TokenUpdate) -> TokenView:
    hugging_face.save_token(body.token.strip())
    return get_token()


@router.get("/token/check", response_model=TokenCheck)
def check_token() -> TokenCheck:
    return TokenCheck(problem=hugging_face.find_problem())
