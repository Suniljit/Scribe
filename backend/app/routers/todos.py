from fastapi import APIRouter, HTTPException

from app.models import Todo, UpdateTodosRequest
from app.todos import list_todos, set_status

router = APIRouter(prefix="/api/todos", tags=["todos"])


@router.get("", response_model=list[Todo])
def get_todos() -> list[Todo]:
    return list_todos()


@router.patch("", response_model=list[Todo])
def update_todos(req: UpdateTodosRequest) -> list[Todo]:
    """Checks off, deletes or restores any number of to-dos at once. Returns
    the ones it changed."""
    updated = set_status(req.ids, req.status)
    if not updated:
        raise HTTPException(status_code=404, detail="To-do not found")
    return updated
