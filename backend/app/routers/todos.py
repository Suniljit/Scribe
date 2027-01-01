from fastapi import APIRouter, HTTPException

from app.models import (
    People,
    Todo,
    TodoDueRequest,
    TodoOwnerRequest,
    UpdateTodosRequest,
)
from app.todos import list_todos, people, set_due, set_owner, set_status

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


@router.get("/people/{recording_id}", response_model=People)
def get_people(recording_id: str) -> People:
    return people(recording_id)


@router.patch("/{todo_id}/owner", response_model=Todo)
def update_owner(todo_id: str, req: TodoOwnerRequest) -> Todo:
    todo = set_owner(todo_id, req.owner)
    if todo is None:
        raise HTTPException(status_code=404, detail="To-do not found")
    return todo


@router.patch("/{todo_id}/due", response_model=Todo)
def update_due(todo_id: str, req: TodoDueRequest) -> Todo:
    todo = set_due(todo_id, req.due)
    if todo is None:
        raise HTTPException(status_code=404, detail="To-do not found")
    return todo
