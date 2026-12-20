"""Story mode: one family's journey from search to issued ticket, chapter by chapter."""

from fastapi import APIRouter

from api.state import ok, system
from engine.story import StoryService

router = APIRouter(prefix="/story", tags=["story"])
_story = StoryService(system)


@router.get("")
def chapters():
    return ok(_story.chapters())


@router.post("/{n}")
def chapter(n: int):
    """Wipe the story's train run, replay chapters 0..n, return chapter n with its inspector."""
    result, inspector = _story.run(n)   # api.main serialises requests: no other call runs meanwhile
    return ok(result, inspector)
