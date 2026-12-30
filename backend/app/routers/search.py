from fastapi import APIRouter

from app.search import MeetingMatches, search

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("", response_model=list[MeetingMatches])
def search_meetings(q: str) -> list[MeetingMatches]:
    return search(q)
