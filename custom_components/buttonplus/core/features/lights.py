"""Lights feature: scenes (single & cycle), light toggles, dimming, and status screen. No HA imports."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any

from ..actions import Action, CallService, SetLocal
from ..compositor import LedLayer, Priority
from ..glyphs import drawable
from ..inputs import Inputs
from ..layout import Layout
from ..plan import ItemPlan, PagePlan, Problem
from ..requirements import Requirements
from ..settings import LightButton, LightsSettings

_DIM_LABELS = {"dim_up": "+", "dim_down": "-"}
SCENE_SETTLE_SECONDS = 3
DIM_REPEAT_INTERVAL = timedelta(milliseconds=300)


def _scene_name(entity_id: str, inputs: Inputs) -> str:
    state = inputs.state(entity_id)
    if state is not None:
        friendly = state.attributes.get("friendly_name")
        if isinstance(friendly, str) and friendly.strip():
            rendered = drawable(friendly.strip())[0]
            if rendered:
                return rendered
    slug = entity_id.split(".", 1)[-1].replace("_", " ").strip()
    return drawable(slug.title() if slug else entity_id)[0]


def _light_fingerprint(entity_id: str, inputs: Inputs) -> list[Any]:
    state = inputs.state(entity_id)
    if state is None:
        return [None, None, None, None, None, None, None]
    attrs = state.attributes
    return [
        state.state,
        attrs.get("brightness"),
        attrs.get("color_temp_kelvin"),
        attrs.get("color_temp"),
        attrs.get("rgb_color"),
        attrs.get("hs_color"),
        attrs.get("xy_color"),
    ]


def _scene_light_ids(scene_id: str, inputs: Inputs) -> tuple[str, ...]:
    state = inputs.state(scene_id)
    if state is None:
        return ()
    raw = state.attributes.get("entity_id")
    if isinstance(raw, str):
        return (raw,) if raw else ()
    if isinstance(raw, list | tuple):
        return tuple(e for e in raw if isinstance(e, str) and e)
    return ()


def reconcile_local(
    config: LightsSettings,
    inputs: Inputs,
    local: Mapping[str, Any],
    now: datetime | None = None,
) -> dict[str, Any]:
    """Clear active scene when any light in that scene changes state or brightness.

    While within the post-press settle window, light transitions caused by the scene
    itself are absorbed into the snapshot rather than clearing the active scene.
    """
    updated = dict(local)
    active_scene = updated.get("active_scene")
    if not active_scene:
        return updated
    settle_raw = updated.get("scene_settle_until")
    if now is not None and isinstance(settle_raw, str):
        try:
            settle_until = datetime.fromisoformat(settle_raw)
        except ValueError:
            settle_until = None
        if settle_until is not None and now < settle_until:
            light_ids = _scene_light_ids(str(active_scene), inputs)
            updated["scene_snapshot"] = {eid: _light_fingerprint(eid, inputs) for eid in light_ids}
            return updated
    snapshot = updated.get("scene_snapshot")
    if not isinstance(snapshot, dict):
        return updated
    for entity_id, expected in snapshot.items():
        if _light_fingerprint(entity_id, inputs) != list(expected):
            updated.pop("active_scene", None)
            updated.pop("active_scene_button", None)
            updated.pop("scene_snapshot", None)
            updated.pop("scene_settle_until", None)
            break
    return updated


class Lights:
    type = "lights"

    def validate(self, config: LightsSettings, layout: Layout) -> list[Problem]:
        problems: list[Problem] = []
        for btn in config.buttons:
            ref = f"button/{btn.button}"
            if btn.button not in layout.buttons:
                problems.append(Problem("lights_button_missing", ref))
            if btn.kind == "scenes" and not btn.scenes:
                problems.append(Problem("lights_scenes_missing", ref))
            elif btn.kind == "light" and not btn.entity:
                problems.append(Problem("lights_entity_missing", ref))
            elif btn.kind in ("dim_up", "dim_down") and not config.dim_entity:
                problems.append(Problem("lights_dim_entity_missing", ref))
        return problems

    def requirements(self, config: LightsSettings) -> Requirements:
        entities: set[str] = set()
        domains: set[str] = set()
        if config.dim_entity:
            entities.add(config.dim_entity)
        for btn in config.buttons:
            if btn.entity:
                entities.add(btn.entity)
            if btn.kind == "scenes" and btn.scenes:
                entities.update(btn.scenes)
                domains.add("light")
        return Requirements(entities=frozenset(entities), domains=frozenset(domains))

    def plan(self, config: LightsSettings, layout: Layout) -> PagePlan:
        if not layout.has_display:
            return PagePlan(items=())
        return PagePlan(
            items=(
                ItemPlan(slot="title", x=0, y=18, width=100, fontsize=2, align="center"),
                ItemPlan(slot="detail", x=0, y=44, width=100, fontsize=4, align="center"),
            )
        )

    def render_slots(
        self,
        config: LightsSettings,
        inputs: Inputs,
        local: Mapping[str, Any] | None = None,
    ) -> dict[str, str]:
        configured_lights = {
            e for e in (config.dim_entity, *(b.entity for b in config.buttons if b.kind == "light")) if e
        }
        configured_scenes = {s for b in config.buttons if b.kind == "scenes" for s in b.scenes}

        active_scene = local.get("active_scene") if local else None
        last_entity = local.get("last_entity") if local else None
        last_light = local.get("last_light") if local else None

        target: str | None = None
        if isinstance(last_entity, str) and last_entity:
            if last_entity.startswith("scene."):
                if active_scene == last_entity and last_entity in configured_scenes:
                    target = last_entity
            elif last_entity in configured_lights:
                target = last_entity

        if target is None and isinstance(active_scene, str) and active_scene in configured_scenes:
            target = active_scene
        if target is None and isinstance(last_light, str) and last_light in configured_lights:
            target = last_light
        if target is None and config.dim_entity:
            target = config.dim_entity
        if target is None:
            first_light = next((b.entity for b in config.buttons if b.kind == "light" and b.entity), None)
            if first_light:
                target = first_light

        if target is None:
            return {"title": "Lights", "detail": ""}

        title = _scene_name(target, inputs)
        if target.startswith("scene."):
            return {"title": title, "detail": "Scene"}

        st = inputs.state(target)
        if st is None or st.state in ("unavailable", "unknown"):
            detail = "--"
        elif st.state == "off":
            detail = "Off"
        elif st.state == "on":
            bri = st.attributes.get("brightness")
            if isinstance(bri, int | float) and not isinstance(bri, bool):
                pct = max(0, min(100, round(float(bri) * 100 / 255)))
                detail = f"{pct}%"
            else:
                detail = "On"
        else:
            detail = drawable(st.state)[0]
        return {"title": title, "detail": detail}

    def button_label(self, btn: LightButton, inputs: Inputs, local: Mapping[str, Any] | None = None) -> str:
        if btn.kind == "scenes":
            active_btn = local.get("active_scene_button") if local else None
            active_scene = local.get("active_scene") if local else None
            if len(btn.scenes) > 1 and active_btn == btn.button and active_scene in btn.scenes:
                return _scene_name(str(active_scene), inputs)
            if btn.label:
                return drawable(btn.label)[0]
            if btn.scenes:
                return _scene_name(btn.scenes[0], inputs)
            return ""
        if btn.label:
            return drawable(btn.label)[0]
        if btn.kind in _DIM_LABELS:
            return _DIM_LABELS[btn.kind]
        if btn.kind == "light" and btn.entity:
            return _scene_name(btn.entity, inputs)
        return ""

    def led_layers(
        self,
        config: LightsSettings,
        page_number: int,
        inputs: Inputs,
        local: Mapping[str, Any] | None = None,
    ) -> list[LedLayer]:
        layers: list[LedLayer] = []
        active_btn = local.get("active_scene_button") if local else None
        active_scene = local.get("active_scene") if local else None
        for btn in config.buttons:
            if btn.kind == "scenes" and active_btn == btn.button and active_scene in btn.scenes:
                layers.append(LedLayer(btn.button, "front", btn.color, Priority.FEATURE, page_number))
            elif btn.kind == "light" and btn.entity:
                st = inputs.state(btn.entity)
                if st is not None and st.state == "on":
                    layers.append(LedLayer(btn.button, "front", btn.color, Priority.FEATURE, page_number))
        return layers

    def on_press(
        self,
        config: LightsSettings,
        page_ref: str,
        button_pos: int,
        inputs: Inputs,
        local: Mapping[str, Any] | None = None,
        now: datetime | None = None,
    ) -> list[Action]:
        btn = next((b for b in config.buttons if b.button == button_pos), None)
        if btn is None:
            return []
        if btn.kind == "scenes":
            if not btn.scenes:
                return []
            updated = dict(local) if local else {}
            if len(btn.scenes) == 1:
                scene_id = btn.scenes[0]
            else:
                active_btn = updated.get("active_scene_button")
                active_scene = updated.get("active_scene")
                if active_btn == btn.button and active_scene in btn.scenes:
                    idx = (btn.scenes.index(str(active_scene)) + 1) % len(btn.scenes)
                else:
                    idx = 0
                scene_id = btn.scenes[idx]
            light_ids = _scene_light_ids(scene_id, inputs)
            snapshot = {eid: _light_fingerprint(eid, inputs) for eid in light_ids}
            updated["active_scene"] = scene_id
            updated["active_scene_button"] = btn.button
            updated["scene_snapshot"] = snapshot
            updated["last_entity"] = scene_id
            if now is not None:
                updated["scene_settle_until"] = (now + timedelta(seconds=SCENE_SETTLE_SECONDS)).isoformat()
            else:
                updated.pop("scene_settle_until", None)
            return [SetLocal(page_ref, updated), CallService("scene", "turn_on", scene_id)]
        if btn.kind == "light":
            if not btn.entity:
                return []
            updated = dict(local) if local else {}
            active_scene = updated.get("active_scene")
            snapshot = updated.get("scene_snapshot")
            in_snapshot = isinstance(snapshot, dict) and btn.entity in snapshot
            in_scene = isinstance(active_scene, str) and btn.entity in _scene_light_ids(active_scene, inputs)
            if in_snapshot or in_scene:
                updated.pop("active_scene", None)
                updated.pop("active_scene_button", None)
                updated.pop("scene_snapshot", None)
                updated.pop("scene_settle_until", None)
            updated["last_entity"] = btn.entity
            updated["last_light"] = btn.entity
            return [SetLocal(page_ref, updated), CallService("light", "toggle", btn.entity)]
        if btn.kind in ("dim_up", "dim_down"):
            return self._dim_actions(config, page_ref, btn.kind, inputs, local, now=now, is_repeat=False)
        return []

    def on_repeat(
        self,
        config: LightsSettings,
        page_ref: str,
        button_pos: int,
        inputs: Inputs,
        local: Mapping[str, Any] | None = None,
        now: datetime | None = None,
    ) -> list[Action]:
        btn = next((b for b in config.buttons if b.button == button_pos), None)
        if btn is None or btn.kind not in ("dim_up", "dim_down"):
            return []
        return self._dim_actions(config, page_ref, btn.kind, inputs, local, now=now, is_repeat=True)

    def _dim_actions(
        self,
        config: LightsSettings,
        page_ref: str,
        kind: str,
        inputs: Inputs,
        local: Mapping[str, Any] | None,
        *,
        now: datetime | None,
        is_repeat: bool,
    ) -> list[Action]:
        if not config.dim_entity:
            return []
        updated = dict(local) if local else {}
        if is_repeat and now is not None:
            last_raw = updated.get("last_dim_at")
            if isinstance(last_raw, str):
                try:
                    last_at = datetime.fromisoformat(last_raw)
                except ValueError:
                    last_at = None
                if last_at is not None and (now - last_at) < DIM_REPEAT_INTERVAL:
                    return []
        active_scene = updated.get("active_scene")
        snapshot = updated.get("scene_snapshot")
        in_snapshot = isinstance(snapshot, dict) and config.dim_entity in snapshot
        in_scene = isinstance(active_scene, str) and config.dim_entity in _scene_light_ids(
            active_scene, inputs
        )
        st = inputs.state(config.dim_entity)
        bri = st.attributes.get("brightness") if st is not None else None
        is_noop = (
            st is not None
            and (
                (kind == "dim_up" and st.state == "on" and isinstance(bri, int | float) and bri >= 255)
                or (kind == "dim_down" and st.state == "off")
            )
        )
        if (in_snapshot or in_scene) and not is_noop:
            updated.pop("active_scene", None)
            updated.pop("active_scene_button", None)
            updated.pop("scene_snapshot", None)
            updated.pop("scene_settle_until", None)
        step = config.dim_step if kind == "dim_up" else -config.dim_step
        updated["last_entity"] = config.dim_entity
        updated["last_light"] = config.dim_entity
        if now is not None:
            updated["last_dim_at"] = now.isoformat()
        return [
            SetLocal(page_ref, updated),
            CallService("light", "turn_on", config.dim_entity, {"brightness_step_pct": step}),
        ]


LIGHTS = Lights()
