"""Story mode: one family's journey from search to issued ticket, chapter by chapter."""

import threading

from fastapi import APIRouter

from api.state import ok, system
from engine.story import StoryService

router = APIRouter(prefix="/story", tags=["story"])
_story = StoryService(system)
_lock = threading.Lock()   # a replay wipes and rebuilds the run: never two at once


@router.get("")
def chapters():
    return ok(_story.chapters())


@router.post("/{n}")
def chapter(n: int):
    """Wipe the story's train run, replay chapters 0..n, return chapter n with its inspector."""
    with _lock:
        result, inspector = _story.run(n)
    return ok(result, inspector)
