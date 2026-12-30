import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.call_detection import (
    END_DELAY_SECONDS,
    START_DELAY_SECONDS,
    AudioProcess,
    CallDetectionUnavailable,
    CallEvent,
    CallTracker,
    apps_in_call,
    match_app,
)
from app.routers import calls

TEAMS = "Microsoft Teams"


def _app(bundle_id: str):
    app = match_app(bundle_id, "")
    assert app is not None
    return app


@pytest.mark.parametrize(
    ("bundle_id", "path", "expected"),
    [
        ("com.microsoft.teams2", "", TEAMS),
        ("com.microsoft.teams2.modulehost", "", TEAMS),
        ("", "/Applications/Microsoft Teams.app/Contents/MacOS/MSTeams", TEAMS),
        ("com.tinyspeck.slackmacgap.helper", "", "Slack"),
        ("us.zoom.xos", "", "Zoom"),
        ("com.spotify.client", "/Applications/Spotify.app/Contents/MacOS/Spotify", None),
        ("com.github.Electron", "", None),
    ],
)
def test_match_app(bundle_id, path, expected):
    app = match_app(bundle_id, path)
    assert (app.name if app else None) == expected


def test_teams_needs_only_the_mic():
    teams = _app("com.microsoft.teams2")
    assert apps_in_call([AudioProcess(teams, True, False)]) == {TEAMS}
    assert apps_in_call([AudioProcess(teams, False, True)]) == set()


def test_slack_needs_mic_and_output_from_any_of_its_processes():
    slack = _app("com.tinyspeck.slackmacgap")
    mic = AudioProcess(slack, True, False)
    speaker = AudioProcess(slack, False, True)
    assert apps_in_call([mic]) == set()
    assert apps_in_call([speaker]) == set()
    assert apps_in_call([mic, speaker]) == {"Slack"}


def test_muting_does_not_end_a_call():
    slack = _app("com.tinyspeck.slackmacgap")
    muted = [AudioProcess(slack, False, True)]
    assert apps_in_call(muted, {"Slack"}) == {"Slack"}
    assert apps_in_call(muted, {TEAMS}) == set()
    assert apps_in_call([AudioProcess(slack, False, False)], {"Slack"}) == set()


def test_tracker_reports_a_call_once_it_lasts():
    tracker = CallTracker()
    assert tracker.update({TEAMS}, 0) == []
    assert tracker.seconds_until_next(0.5) == START_DELAY_SECONDS - 0.5
    assert tracker.update({TEAMS}, START_DELAY_SECONDS) == [CallEvent("started", TEAMS)]
    assert tracker.update({TEAMS}, 100) == []
    assert tracker.seconds_until_next(100) is None


def test_tracker_ignores_a_brief_mic_use():
    tracker = CallTracker()
    tracker.update({TEAMS}, 0)
    assert tracker.update(set(), 1) == []
    assert tracker.seconds_until_next(1) is None
    # A later use starts its own wait.
    assert tracker.update({TEAMS}, 50) == []


def test_tracker_keeps_a_call_through_a_short_drop_then_ends_it():
    tracker = CallTracker()
    tracker.update({TEAMS}, 0)
    tracker.update({TEAMS}, 2)
    assert tracker.update(set(), 10) == []
    assert tracker.update({TEAMS}, 15) == []
    assert tracker.update(set(), 20) == []
    assert tracker.update(set(), 20 + END_DELAY_SECONDS) == [CallEvent("ended", TEAMS)]


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(calls.router)
    return TestClient(app)


def test_events_are_sent_and_watching_stops_on_disconnect(monkeypatch):
    stopped = []

    async def fake_watch():
        try:
            yield CallEvent("started", TEAMS)
            await asyncio.Event().wait()
        finally:
            stopped.append(True)

    monkeypatch.setattr(calls, "watch_calls", fake_watch)
    with _client().websocket_connect("/api/calls/events") as ws:
        assert ws.receive_json() == {"type": "started", "app": TEAMS}
        assert not stopped
    assert stopped


def test_unavailable_closes_with_its_own_code(monkeypatch):
    async def fake_watch():
        raise CallDetectionUnavailable("needs macOS")
        yield

    monkeypatch.setattr(calls, "watch_calls", fake_watch)
    with (
        _client().websocket_connect("/api/calls/events") as ws,
        pytest.raises(WebSocketDisconnect) as exc,
    ):
        ws.receive_json()
    assert exc.value.code == calls.CLOSE_UNAVAILABLE
