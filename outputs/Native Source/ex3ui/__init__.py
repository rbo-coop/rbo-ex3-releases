"""Custom UI for the EX3 Mac host: party setup, creation flow, skill hotkeys.

Engine-independent: screens take plain view tuples and return a cached Scene
that is applied to the rendered tavern frame each display frame."""
from . import creation, data, hotkeys, hud, icons, multiplayer, party, pause, saves, skills, status, guide, tavern
from .canvas import Canvas


class SceneCache:
    """Rebuild a screen only when its view key changes."""

    def __init__(self, size=16):
        self.size = size
        self.items = {}

    def get(self, key, build):
        scene = self.items.get(key)
        if scene is None:
            if len(self.items) >= self.size:
                self.items.clear()
            scene = self.items[key] = build()
        return scene


def present(buf, scene, scale=1):
    """Apply a scene to a (640*scale)x(480*scale) BGRA bytearray in place."""
    if scale == 1:
        scene.apply(Canvas(buf))
    else:
        scene.apply_scaled(buf, scale)
    return buf
