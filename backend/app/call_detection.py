"""Notices when a call app starts or stops using the microphone (ADR 0012).

Reads only which apps have audio running, never the audio itself, so it needs
no macOS permission. CoreAudio calls back when that changes, so nothing polls.
"""

import asyncio
import ctypes
import sys
import time
from collections.abc import AsyncGenerator, Callable, Iterable
from dataclasses import dataclass
from typing import Any, Literal

# How long an app must hold the mic before it counts as a call, and be without
# audio before the call counts as over. The second covers device switches and
# reconnects, which would otherwise end a recording mid-call.
START_DELAY_SECONDS = 2.0
END_DELAY_SECONDS = 10.0
# Joining a call changes several properties at once, and the running state can
# lag the callback slightly (60 ms measured).
SETTLE_SECONDS = 0.2


@dataclass(frozen=True)
class CallApp:
    name: str
    bundle_prefix: str
    path_part: str
    # Slack also opens the mic to record a voice clip, which plays nothing.
    needs_output: bool = False


# Calls often run in a helper process with its own bundle id, or none, so match
# on a prefix or on the app's folder.
CALL_APPS = (
    CallApp("Microsoft Teams", "com.microsoft.teams", "/Microsoft Teams"),
    CallApp("Slack", "com.tinyspeck.slackmacgap", "/Slack.app/", needs_output=True),
    CallApp("Zoom", "us.zoom.", "/zoom.us.app/"),
)


@dataclass(frozen=True)
class AudioProcess:
    app: CallApp
    input_running: bool
    output_running: bool


@dataclass(frozen=True)
class CallEvent:
    type: Literal["started", "ended"]
    app: str


def match_app(bundle_id: str, path: str) -> CallApp | None:
    for app in CALL_APPS:
        if bundle_id.lower().startswith(app.bundle_prefix) or app.path_part in path:
            return app
    return None


def apps_in_call(
    processes: Iterable[AudioProcess], already_in_call: Iterable[str] = ()
) -> set[str]:
    """Which apps look in a call. A call that has begun lasts while its app uses
    any audio, because muting can release the mic."""
    processes = list(processes)
    with_input = {p.app for p in processes if p.input_running}
    with_output = {p.app for p in processes if p.output_running}
    beginning = {a.name for a in with_input if not a.needs_output or a in with_output}
    using_audio = {a.name for a in with_input | with_output}
    return beginning | (using_audio & set(already_in_call))


class CallTracker:
    """Turns "which apps look in a call right now" into start and end events."""

    def __init__(self) -> None:
        self.calls: set[str] = set()
        # When each app's state began to differ from what was last reported.
        self._changing_since: dict[str, float] = {}

    def update(self, active: set[str], now: float) -> list[CallEvent]:
        events: list[CallEvent] = []
        for app in active ^ self.calls:
            if now - self._changing_since.setdefault(app, now) < self._delay(app):
                continue
            if app in self.calls:
                self.calls.remove(app)
                events.append(CallEvent("ended", app))
            else:
                self.calls.add(app)
                events.append(CallEvent("started", app))
        changing = active ^ self.calls
        self._changing_since = {
            app: since for app, since in self._changing_since.items() if app in changing
        }
        return events

    def seconds_until_next(self, now: float) -> float | None:
        """Time until a pending change is due, or None when nothing is pending."""
        due = [s + self._delay(a) - now for a, s in self._changing_since.items()]
        return max(0.0, min(due)) if due else None

    def _delay(self, app: str) -> float:
        return END_DELAY_SECONDS if app in self.calls else START_DELAY_SECONDS


class _Address(ctypes.Structure):
    _fields_ = [
        ("selector", ctypes.c_uint32),
        ("scope", ctypes.c_uint32),
        ("element", ctypes.c_uint32),
    ]


def _address(selector: bytes, scope: bytes = b"glob") -> _Address:
    return _Address(int.from_bytes(selector, "big"), int.from_bytes(scope, "big"), 0)


# Selectors from CoreAudio/AudioHardware.h.
_SYSTEM_OBJECT = 1
_PROCESS_LIST = _address(b"prs#")
_PROCESS_PID = _address(b"ppid")
_PROCESS_BUNDLE_ID = _address(b"pbid")
_INPUT_RUNNING = _address(b"piri")
_OUTPUT_RUNNING = _address(b"piro")
# Listen to these instead of the two above: macOS 27.3 accepts listeners on
# those but never calls them. The devices a process uses change along with them.
_INPUT_DEVICES = _address(b"pdv#", b"inpt")
_OUTPUT_DEVICES = _address(b"pdv#", b"outp")

_Listener = ctypes.CFUNCTYPE(
    ctypes.c_int32,
    ctypes.c_uint32,
    ctypes.c_uint32,
    ctypes.POINTER(_Address),
    ctypes.c_void_p,
)

# CoreAudio may deliver one last callback after a listener is removed, so the C
# callback must outlive every monitor. It finds its monitor here by key.
_on_change: dict[int, Callable[[], None]] = {}


@_Listener
def _changed(_object: int, _count: int, _addresses: Any, key: int | None) -> int:
    callback = _on_change.get(key or 0)
    if callback is not None:
        callback()
    return 0


class CoreAudioProcesses:
    """The call apps currently using audio. `on_change` runs on a CoreAudio thread."""

    def __init__(self, on_change: Callable[[], None]) -> None:
        self._ca = ctypes.CDLL(
            "/System/Library/Frameworks/CoreAudio.framework/CoreAudio"
        )
        self._cf = ctypes.CDLL(
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
        )
        self._libproc = ctypes.CDLL("/usr/lib/libproc.dylib")
        address = ctypes.POINTER(_Address)
        size = ctypes.POINTER(ctypes.c_uint32)
        u32, ptr = ctypes.c_uint32, ctypes.c_void_p
        self._ca.AudioObjectHasProperty.argtypes = [u32, address]
        self._ca.AudioObjectHasProperty.restype = ctypes.c_ubyte
        self._ca.AudioObjectGetPropertyDataSize.argtypes = [u32, address, u32, ptr, size]
        self._ca.AudioObjectGetPropertyData.argtypes = [u32, address, u32, ptr, size, ptr]
        for name in ("AudioObjectAddPropertyListener", "AudioObjectRemovePropertyListener"):
            getattr(self._ca, name).argtypes = [u32, address, _Listener, ptr]
        self._cf.CFStringGetCString.argtypes = [ptr, ctypes.c_char_p, ctypes.c_long, u32]
        self._cf.CFStringGetCString.restype = ctypes.c_ubyte
        self._cf.CFRelease.argtypes = [ptr]
        self._cf.CFRelease.restype = None
        self._libproc.proc_pidpath.argtypes = [ctypes.c_int, ptr, u32]

        self._key = id(self)
        self._on_change = on_change
        # Call-app processes being listened to, by CoreAudio object id.
        self._watched: dict[int, CallApp] = {}

    def start(self) -> bool:
        """Returns False where macOS can't report audio per app (before 14.2)."""
        if not self._ca.AudioObjectHasProperty(_SYSTEM_OBJECT, _PROCESS_LIST):
            return False
        _on_change[self._key] = self._on_change
        if not self._listen(_SYSTEM_OBJECT, _PROCESS_LIST):
            self.stop()
            return False
        return True

    def stop(self) -> None:
        _on_change.pop(self._key, None)
        self._unlisten(_SYSTEM_OBJECT, _PROCESS_LIST)
        for object_id in self._watched:
            self._unwatch(object_id)
        self._watched = {}

    def snapshot(self) -> list[AudioProcess]:
        object_ids = set(self._process_ids())
        for object_id in self._watched.keys() - object_ids:
            self._unwatch(object_id)
            del self._watched[object_id]
        for object_id in object_ids - self._watched.keys():
            app = match_app(self._bundle_id(object_id), self._path(object_id))
            if app is None:
                continue
            # Listen before reading, so a change in between isn't lost.
            self._listen(object_id, _INPUT_DEVICES)
            self._listen(object_id, _OUTPUT_DEVICES)
            self._watched[object_id] = app
        return [
            AudioProcess(
                app,
                bool(self._uint32(object_id, _INPUT_RUNNING)),
                bool(self._uint32(object_id, _OUTPUT_RUNNING)),
            )
            for object_id, app in self._watched.items()
        ]

    def _listen(self, object_id: int, address: _Address) -> bool:
        status = self._ca.AudioObjectAddPropertyListener(
            object_id, address, _changed, self._key
        )
        return status == 0

    def _unlisten(self, object_id: int, address: _Address) -> None:
        self._ca.AudioObjectRemovePropertyListener(
            object_id, address, _changed, self._key
        )

    def _unwatch(self, object_id: int) -> None:
        self._unlisten(object_id, _INPUT_DEVICES)
        self._unlisten(object_id, _OUTPUT_DEVICES)

    def _process_ids(self) -> list[int]:
        size = ctypes.c_uint32()
        if self._ca.AudioObjectGetPropertyDataSize(
            _SYSTEM_OBJECT, _PROCESS_LIST, 0, None, size
        ):
            return []
        ids = (ctypes.c_uint32 * (size.value // 4))()
        if not self._read(_SYSTEM_OBJECT, _PROCESS_LIST, ids, size):
            return []
        return list(ids[: size.value // 4])

    def _uint32(self, object_id: int, address: _Address) -> int:
        value = ctypes.c_uint32()
        size = ctypes.c_uint32(ctypes.sizeof(value))
        return value.value if self._read(object_id, address, value, size) else 0

    def _bundle_id(self, object_id: int) -> str:
        value = ctypes.c_void_p()
        size = ctypes.c_uint32(ctypes.sizeof(value))
        if (
            not self._read(object_id, _PROCESS_BUNDLE_ID, value, size)
            or not value.value
        ):
            return ""
        buffer = ctypes.create_string_buffer(512)
        utf8 = 0x08000100
        ok = self._cf.CFStringGetCString(value, buffer, len(buffer), utf8)
        self._cf.CFRelease(value)
        return buffer.value.decode() if ok else ""

    def _path(self, object_id: int) -> str:
        buffer = ctypes.create_string_buffer(4096)
        pid = self._uint32(object_id, _PROCESS_PID)
        self._libproc.proc_pidpath(pid, buffer, len(buffer))
        return buffer.value.decode(errors="replace")

    def _read(
        self, object_id: int, address: _Address, out: Any, size: ctypes.c_uint32
    ) -> bool:
        status = self._ca.AudioObjectGetPropertyData(
            object_id, address, 0, None, size, ctypes.byref(out)
        )
        return status == 0


class CallDetectionUnavailable(Exception):
    pass


async def watch_calls() -> AsyncGenerator[CallEvent, None]:
    """Yields calls starting and ending, including one already in progress.

    Raises CallDetectionUnavailable where the system can't report them.
    """
    if sys.platform != "darwin":
        raise CallDetectionUnavailable("Call detection needs macOS")

    loop = asyncio.get_running_loop()
    changed = asyncio.Event()

    def on_change() -> None:
        try:
            loop.call_soon_threadsafe(changed.set)
        except RuntimeError:
            pass  # The backend is shutting down.

    source = CoreAudioProcesses(on_change)
    if not source.start():
        raise CallDetectionUnavailable("Call detection needs macOS 14.2 or later")

    tracker = CallTracker()
    try:
        while True:
            changed.clear()
            # In a thread because CoreAudio can stall while devices change, and
            # this event loop also receives the audio being recorded.
            processes = await asyncio.to_thread(source.snapshot)
            active = apps_in_call(processes, tracker.calls)
            for event in tracker.update(active, time.monotonic()):
                yield event
            try:
                await asyncio.wait_for(
                    changed.wait(), tracker.seconds_until_next(time.monotonic())
                )
                await asyncio.sleep(SETTLE_SECONDS)
            except TimeoutError:
                pass
    finally:
        source.stop()
