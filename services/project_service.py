"""JSON persistence service for saving and loading ProjectState files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.exceptions import ProjectFileError
from core.models import ProjectState
from services.logger import get_logger

logger = get_logger(__name__)


def _validate_project_payload(payload: Any) -> dict[str, Any]:
    """Verify the top-level JSON structure before deserializing a ProjectState."""
    if not isinstance(payload, dict):
        raise ProjectFileError("Invalid project file: root JSON value must be an object.")

    if "calibration" in payload and not isinstance(payload["calibration"], dict):
        raise ProjectFileError("Invalid project file: 'calibration' must be an object.")

    if "curves" in payload and not isinstance(payload["curves"], list):
        raise ProjectFileError("Invalid project file: 'curves' must be a list.")

    return payload


class ProjectService:
    """Handles serialization and deserialization of ProjectState JSON files."""

    def save_project(self, state: ProjectState, file_path: Path | str) -> Path:
        """Serialize a ProjectState to a UTF-8 JSON file.

        Args:
            state: The project state to persist.
            file_path: Destination path for the JSON file.

        Returns:
            The resolved Path that was written.

        Raises:
            ProjectFileError: If serialization or file writing fails.
        """
        if not isinstance(state, ProjectState):
            raise ProjectFileError(
                f"Expected a ProjectState instance, got {type(state).__name__}."
            )

        target_path = Path(file_path)
        try:
            payload = state.to_dict()
            target_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(payload, indent=2, ensure_ascii=False)
            target_path.write_text(serialized, encoding="utf-8")
        except (OSError, TypeError, ValueError) as exc:
            logger.error("Failed to save project to '%s': %s", target_path, exc)
            raise ProjectFileError(
                f"Could not save project file '{target_path}': {exc}"
            ) from exc

        logger.info("Saved project to '%s'.", target_path)
        return target_path

    def load_project(self, file_path: Path | str) -> ProjectState:
        """Load and validate a ProjectState from a UTF-8 JSON file.

        Args:
            file_path: Path to an existing project JSON file.

        Returns:
            The deserialized ProjectState instance.

        Raises:
            ProjectFileError: If the file cannot be read, contains invalid JSON,
                or fails schema validation.
        """
        try:
            source_path = Path(file_path)
            exists = source_path.is_file()
        except (OSError, ValueError) as exc:
            raise ProjectFileError(f"Invalid project file path '{file_path}': {exc}") from exc

        if not exists:
            raise ProjectFileError(f"Project file does not exist: '{source_path}'.")

        try:
            raw_text = source_path.read_text(encoding="utf-8")
            raw_data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            logger.error("Malformed JSON in project file '%s': %s", source_path, exc)
            raise ProjectFileError(
                f"Malformed JSON in project file '{source_path}': {exc}"
            ) from exc
        except OSError as exc:
            logger.error("Failed to read project file '%s': %s", source_path, exc)
            raise ProjectFileError(
                f"Could not read project file '{source_path}': {exc}"
            ) from exc

        payload = _validate_project_payload(raw_data)

        try:
            state = ProjectState.from_dict(payload)
        except (KeyError, TypeError, ValueError) as exc:
            logger.error("Schema validation failed for '%s': %s", source_path, exc)
            raise ProjectFileError(
                f"Invalid project schema in '{source_path}': {exc}"
            ) from exc

        # Ensure active_curve_id references an existing curve when curves are present.
        if state.active_curve_id is not None and state.get_active_curve() is None:
            logger.warning(
                "Active curve id '%s' not found in loaded curves; resetting selection.",
                state.active_curve_id,
            )
            state.active_curve_id = state.curves[0].id if state.curves else None

        logger.info(
            "Loaded project from '%s' (%d curve(s)).",
            source_path,
            len(state.curves),
        )
        return state
