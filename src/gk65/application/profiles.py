"""Profile/layout lifecycle, undo/redo, and change bookkeeping.

Mixin for :class:`~gk65.application.controller.AppController`; relies on
the attributes AppController.__init__ sets up.
"""

from __future__ import annotations

import json
from typing import Any

from ..model.keymap import Keymap, KeymapError
from ..model.lighting import LightingError, LightingState
from ..model.macro import MacroError, MacroLibrary
from ..storage import (
    LayoutCollection,
    LayoutSlot,
    LayoutStore,
    ProfileError,
    default_layout_collection,
    normalise_layout_collection,
)


class ProfilesMixin:
    def _layout_store(self) -> LayoutStore | None:
        store = self.store
        if store is not None and hasattr(store, "load_collection") and hasattr(store, "save_collection"):
            return store  # type: ignore[return-value]
        return None

    def _slot_from_current(self, name: str | None = None) -> LayoutSlot:
        slot = self._layouts.get_active()
        return LayoutSlot(
            overrides=self.keymap.to_dict(),
            macros=self.macros.to_list(),
            fn_overrides=self.keymap.fn_to_dict(),
            lighting=self.lighting.to_dict(),
            name=(name if name is not None else slot.name),
            locked=slot.locked,
        )

    def _apply_slot_to_editor(self, slot: LayoutSlot) -> None:
        # Build all three first: if any validation fails, the editor
        # keeps its previous consistent state instead of a mix of
        # new keymap + old macros/lighting.
        keymap = Keymap.from_profile(self.layout, slot.overrides, slot.fn_overrides)
        macros = MacroLibrary.from_list(slot.macros)
        lighting = LightingState.from_dict(slot.lighting)
        self.keymap = keymap
        self.macros = macros
        self.lighting = lighting
        self._reset_undo()

    # ------------------------------------------------------------------
    # Undo / redo
    # ------------------------------------------------------------------
    def _snapshot_editor(self) -> dict[str, Any]:
        return {
            "overrides": self.keymap.to_dict(),
            "fn_overrides": self.keymap.fn_to_dict(),
            "macros": self.macros.to_list(),
            "lighting": self.lighting.to_dict(),
        }

    def _restore_editor(self, snapshot: dict[str, Any]) -> None:
        self._restoring = True
        try:
            self.keymap = Keymap.from_profile(
                self.layout, snapshot["overrides"], snapshot["fn_overrides"]
            )
            self.macros = MacroLibrary.from_list(snapshot["macros"])
            self.lighting = LightingState.from_dict(snapshot["lighting"])
        finally:
            self._restoring = False

    def _reset_undo(self) -> None:
        if not hasattr(self, "_undo_stack"):
            return
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._undo_baseline = self._snapshot_editor()

    @property
    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    def undo(self) -> bool:
        if not self._undo_stack:
            self._set_status("Nothing to undo", "info")
            return False
        self._redo_stack.append(self._snapshot_editor())
        self._restore_editor(self._undo_stack.pop())
        self._undo_baseline = self._snapshot_editor()
        self._pending = True
        self.save_profile()
        self._set_status("Undid the last change", "info")
        self._notify("profile")
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            self._set_status("Nothing to redo", "info")
            return False
        self._undo_stack.append(self._snapshot_editor())
        self._restore_editor(self._redo_stack.pop())
        self._undo_baseline = self._snapshot_editor()
        self._pending = True
        self.save_profile()
        self._set_status("Redid the change", "info")
        self._notify("profile")
        return True

    def _load_profile(self) -> None:
        if self.store is None:
            self._layouts = default_layout_collection()
            return
        layout_store = self._layout_store()
        try:
            if layout_store is not None:
                loaded = layout_store.load_collection()
                self._layouts = normalise_layout_collection(loaded)
            else:
                profile = self.store.load()  # type: ignore[attr-defined]
                if profile is None:
                    self._layouts = default_layout_collection()
                    return
                self._layouts = normalise_layout_collection(LayoutCollection(
                    layouts=[LayoutSlot(
                        overrides=profile.overrides,
                        macros=profile.macros,
                        fn_overrides=profile.fn_overrides,
                        lighting=profile.lighting,
                        name=getattr(profile, "name", "Layout 1"),
                    )],
                    active_index=0,
                ))
        except ProfileError as exc:
            self._last_error = str(exc)
            self._set_status(f"Could not load layouts: {exc}", "error")
            self._layouts = default_layout_collection()
            return
        # Load active layout into editor.
        try:
            self._apply_slot_to_editor(self._layouts.get_active())
        except (KeymapError, MacroError, LightingError) as exc:
            self._last_error = str(exc)
            self._set_status(f"Saved layout is invalid: {exc}", "error")
            return
        self._profile_loaded = True
        self._set_status(f"Loaded {self._layouts.get_active().name}", "info")

    def save_profile(self) -> bool:
        """Persist the current editor state into the active local layout."""
        if self.store is None:
            return True
        try:
            layouts = list(self._layouts.layouts)
            idx = min(max(self._layouts.active_index, 0), len(layouts) - 1)
            layouts[idx] = self._slot_from_current(name=layouts[idx].name)
            self._layouts = normalise_layout_collection(LayoutCollection(
                layouts=layouts,
                active_index=idx,
                device_backup=self._layouts.device_backup,
                backup_taken=self._layouts.backup_taken,
            ))
            layout_store = self._layout_store()
            if layout_store is not None:
                layout_store.save_collection(self._layouts)
            else:
                slot = self._layouts.get_active()
                self.store.save(  # type: ignore[attr-defined]
                    slot.overrides, slot.macros,
                    fn_overrides=slot.fn_overrides, lighting=slot.lighting,
                )
            return True
        except ProfileError as exc:
            self._last_error = str(exc)
            self._set_status(f"Could not save layout: {exc}", "error")
            self._notify("profile")
            return False

    # Layout management (unlimited local profiles, single keyboard onboard config)
    @property
    def layouts(self) -> tuple[LayoutSlot, ...]:
        return tuple(self._layouts.layouts)

    @property
    def active_layout_index(self) -> int:
        return self._layouts.active_index

    @property
    def active_layout_name(self) -> str:
        return self._layouts.get_active().name

    @property
    def active_layout_locked(self) -> bool:
        return bool(self._layouts.get_active().locked)

    def _require_editable(self) -> bool:
        if self.active_layout_locked:
            self._set_status(
                "The default profile is read-only. Create a profile to customize.",
                "warning",
            )
            return False
        return True

    @property
    def device_backup(self) -> LayoutSlot | None:
        return self._layouts.device_backup

    def select_layout(self, index: int) -> bool:
        if not 0 <= index < len(self._layouts.layouts):
            self._set_status("Layout index out of range", "error")
            return False
        # Save current edits into current active slot before switching.
        if not self.save_profile():
            return False
        layouts = list(self._layouts.layouts)
        self._layouts = normalise_layout_collection(LayoutCollection(
            layouts=layouts,
            active_index=index,
            device_backup=self._layouts.device_backup,
            backup_taken=self._layouts.backup_taken,
        ))
        try:
            self._apply_slot_to_editor(self._layouts.get_active())
        except (KeymapError, MacroError, LightingError) as exc:
            self._last_error = str(exc)
            self._set_status(f"Layout is invalid: {exc}", "error")
            return False
        self._pending = False
        self.save_profile()
        self._set_status(f"Loaded {self._layouts.get_active().name}", "info")
        self._notify("layout")
        return True

    def rename_active_layout(self, name: str) -> bool:
        if not self._require_editable():
            return False
        name = name.strip()
        if not name:
            self._set_status("Layout name must not be empty", "warning")
            return False
        layouts = list(self._layouts.layouts)
        idx = self._layouts.active_index
        old = layouts[idx]
        layouts[idx] = LayoutSlot(
            overrides=old.overrides, macros=old.macros,
            fn_overrides=old.fn_overrides, lighting=old.lighting, name=name,
        )
        self._layouts = normalise_layout_collection(LayoutCollection(
            layouts=layouts, active_index=idx,
            device_backup=self._layouts.device_backup,
            backup_taken=self._layouts.backup_taken,
        ))
        self.save_profile()
        self._set_status(f"Renamed layout to {self._layouts.get_active().name}", "info")
        self._notify("layout")
        return True

    def duplicate_layout(self, source_index: int, target_index: int) -> bool:
        if not (0 <= source_index < len(self._layouts.layouts) and 0 <= target_index < len(self._layouts.layouts)):
            self._set_status("Layout index out of range", "error")
            return False
        if self._layouts.layouts[target_index].locked:
            self._set_status("The default profile is read-only", "warning")
            return False
        self.save_profile()
        layouts = list(self._layouts.layouts)
        src = layouts[source_index]
        tgt = layouts[target_index]
        layouts[target_index] = LayoutSlot(
            overrides=json.loads(json.dumps({str(k): v for k, v in src.overrides.items()})),
            macros=json.loads(json.dumps(src.macros)),
            fn_overrides=json.loads(json.dumps({str(k): v for k, v in src.fn_overrides.items()})),
            lighting=json.loads(json.dumps(src.lighting)) if src.lighting is not None else None,
            name=tgt.name,
        )
        # normalize through storage format by reconstructing
        layouts[target_index] = LayoutSlot(
            overrides=dict(src.overrides), macros=json.loads(json.dumps(src.macros)),
            fn_overrides=dict(src.fn_overrides),
            lighting=json.loads(json.dumps(src.lighting)) if src.lighting is not None else None,
            name=tgt.name,
        )
        self._layouts = normalise_layout_collection(LayoutCollection(
            layouts=layouts, active_index=self._layouts.active_index,
            device_backup=self._layouts.device_backup, backup_taken=self._layouts.backup_taken,
        ))
        # If duplicated into active slot, reload editor.
        if target_index == self._layouts.active_index:
            self._apply_slot_to_editor(self._layouts.get_active())
        self.save_profile()
        self._set_status(f"Copied {src.name} to {self._layouts.layouts[target_index].name}", "success")
        self._notify("layout")
        return True

    def reset_active_layout(self) -> bool:
        if not self._require_editable():
            return False
        layouts = list(self._layouts.layouts)
        idx = self._layouts.active_index
        name = layouts[idx].name
        layouts[idx] = LayoutSlot(overrides={}, macros=[], fn_overrides={}, lighting=None, name=name)
        self._layouts = normalise_layout_collection(LayoutCollection(
            layouts=layouts, active_index=idx,
            device_backup=self._layouts.device_backup, backup_taken=self._layouts.backup_taken,
        ))
        self._apply_slot_to_editor(self._layouts.get_active())
        self._pending = False
        self.save_profile()
        self._set_status(f"Reset {name} to defaults", "info")
        self._notify("layout")
        return True

    def create_layout(self, name: str | None = None) -> bool:
        """Create a new empty profile and make it active."""
        layouts = list(self._layouts.layouts)
        default_name = f"Layout {len(layouts) + 1}"
        cleaned = (name or default_name).strip() or default_name
        layouts.append(
            LayoutSlot(
                overrides={},
                macros=[],
                fn_overrides={},
                lighting=None,
                name=cleaned,
            )
        )
        new_index = len(layouts) - 1
        self._layouts = normalise_layout_collection(LayoutCollection(
            layouts=layouts,
            active_index=new_index,
            device_backup=self._layouts.device_backup,
            backup_taken=self._layouts.backup_taken,
        ))
        self._apply_slot_to_editor(self._layouts.get_active())
        self._pending = False
        self.save_profile()
        self._set_status(
            f"Created profile {self._layouts.get_active().name}", "success"
        )
        self._notify("layout")
        return True

    def delete_active_layout(self) -> bool:
        """Delete the active profile; at least one profile always remains."""
        if self.active_layout_locked:
            self._set_status("The default profile cannot be deleted", "warning")
            return False
        if len(self._layouts.layouts) <= 1:
            self._set_status("At least one profile must remain", "warning")
            return False
        layouts = list(self._layouts.layouts)
        index = self._layouts.active_index
        removed = layouts.pop(index)
        new_index = min(index, len(layouts) - 1)
        self._layouts = normalise_layout_collection(LayoutCollection(
            layouts=layouts,
            active_index=new_index,
            device_backup=self._layouts.device_backup,
            backup_taken=self._layouts.backup_taken,
        ))
        self._apply_slot_to_editor(self._layouts.get_active())
        self._pending = False
        self.save_profile()
        self._set_status(f"Deleted profile {removed.name}", "info")
        self._notify("layout")
        return True


    # ------------------------------------------------------------------
    # Apply / persistence
    # ------------------------------------------------------------------
    def _mark_changed(self, kind: str, macro_id: str | None = None) -> None:
        if not self._restoring:
            self._undo_stack.append(self._undo_baseline)
            if len(self._undo_stack) > 50:
                del self._undo_stack[0]
            self._redo_stack.clear()
            self._undo_baseline = self._snapshot_editor()
        self._pending = True
        self.save_profile()
        self._notify(kind, macro_id)
