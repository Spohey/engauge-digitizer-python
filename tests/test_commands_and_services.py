"""Unit tests for models, CommandManager/commands, ProjectService, and ExportService."""

from __future__ import annotations

import json
import math
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from core.commands import (
    AddCalibrationPointCommand,
    AddCurveCommand,
    AddPointCommand,
    BulkAddPointsCommand,
    CommandManager,
    DeleteCurveCommand,
    DeletePointCommand,
    MovePointCommand,
    RenameCurveCommand,
    SortPointsByXCommand,
    UpdateCalibrationCommand,
)
from core.exceptions import ExportError, ProjectFileError, SingularMatrixError
from core.math_engine import MathEngine
from core.models import (
    AutoTraceSettings,
    AxisCalibration,
    CalibrationPoint,
    Curve,
    DataPoint,
    ProjectState,
    ScaleType,
)
from services.export_service import ExportService
from services.project_service import ProjectService


def _sample_calibration() -> AxisCalibration:
    return AxisCalibration(
        points=[
            CalibrationPoint("P1", 0.0, 200.0, 0.0, 0.0),
            CalibrationPoint("P2", 200.0, 200.0, 10.0, 0.0),
            CalibrationPoint("P3", 0.0, 0.0, 0.0, 10.0),
        ],
        x_scale=ScaleType.LINEAR,
        y_scale=ScaleType.LINEAR,
    )


# ---------------------------------------------------------------------------
# Model Serialization Tests
# ---------------------------------------------------------------------------


def test_project_state_and_auto_trace_round_trip() -> None:
    curve = Curve(
        name="Curve 1",
        color="#FF3B30",
        points=[DataPoint(pixel_x=100.0, pixel_y=100.0, data_x=5.0, data_y=5.0)],
    )
    state = ProjectState(
        image_path="plots/example.png",
        calibration=_sample_calibration(),
        curves=[curve],
        active_curve_id=curve.id,
    )
    restored = ProjectState.from_dict(state.to_dict())
    assert restored == state
    assert restored.get_active_curve() == curve

    settings = AutoTraceSettings(hue_tolerance=15, sample_step_px=8)
    assert AutoTraceSettings.from_dict(settings.to_dict()) == settings


def test_axis_calibration_from_dict_rejects_more_than_three_points() -> None:
    payload = {
        "points": [
            {"id": f"P{i}", "pixel_x": float(i), "pixel_y": 0.0, "data_x": float(i), "data_y": 0.0}
            for i in range(4)
        ]
    }
    with pytest.raises(ValueError):
        AxisCalibration.from_dict(payload)


# ---------------------------------------------------------------------------
# CommandManager & Concrete Command Tests
# ---------------------------------------------------------------------------


def test_command_manager_history_bounds_and_clear() -> None:
    state = ProjectState()
    curve = Curve(name="C1", color="#FF3B30")
    state.curves.append(curve)

    manager = CommandManager(max_history=2)
    assert not manager.can_undo
    assert not manager.can_redo
    assert manager.undo() is None
    assert manager.redo() is None

    for i in range(3):
        manager.execute(AddPointCommand(state, curve.id, DataPoint(float(i), float(i))))

    assert len(curve.points) == 3
    assert manager.can_undo
    assert manager.undo_description == "Add Point"

    # Only the 2 most recent commands remain due to max_history=2.
    assert manager.undo() is not None
    assert manager.undo() is not None
    assert manager.undo() is None
    assert len(curve.points) == 1
    assert manager.can_redo

    # Executing a new command clears the redo stack.
    manager.execute(AddPointCommand(state, curve.id, DataPoint(99.0, 99.0)))
    assert not manager.can_redo

    manager.clear()
    assert not manager.can_undo
    assert not manager.can_redo


def test_point_commands_undo_redo_with_math_engine() -> None:
    state = ProjectState(calibration=_sample_calibration())
    engine = MathEngine(state.calibration)
    curve = Curve(name="Signal", color="#007AFF")
    state.curves.append(curve)
    state.active_curve_id = curve.id

    manager = CommandManager()
    pt_a = DataPoint(pixel_x=100.0, pixel_y=100.0, data_x=5.0, data_y=5.0)
    manager.execute(AddPointCommand(state, curve.id, pt_a))
    assert len(curve.points) == 1

    bulk_pts = [DataPoint(50.0, 150.0), DataPoint(150.0, 50.0)]
    manager.execute(BulkAddPointsCommand(state, curve.id, bulk_pts))
    assert len(curve.points) == 3

    manager.execute(
        MovePointCommand(state, curve.id, pt_a.id, new_pixel_x=200.0, new_pixel_y=0.0, math_engine=engine)
    )
    assert math.isclose(pt_a.data_x or 0.0, 10.0, rel_tol=1e-9)
    assert math.isclose(pt_a.data_y or 0.0, 10.0, rel_tol=1e-9)

    manager.undo()
    assert math.isclose(pt_a.pixel_x, 100.0)
    assert math.isclose(pt_a.data_x or 0.0, 5.0, rel_tol=1e-9)

    # Delete middle point and confirm undo restores its original index.
    mid_id = curve.points[1].id
    manager.execute(DeletePointCommand(state, curve.id, mid_id))
    assert len(curve.points) == 2
    assert all(p.id != mid_id for p in curve.points)

    manager.undo()
    assert len(curve.points) == 3
    assert curve.points[1].id == mid_id

    # Undo BulkAddPointsCommand removes all bulk points at once.
    manager.undo()
    assert len(curve.points) == 1


def test_sort_points_by_x_command_undo_redo() -> None:
    # Uncalibrated curve: sorts by pixel_x.
    state = ProjectState()
    p_a = DataPoint(pixel_x=300.0, pixel_y=10.0)
    p_b = DataPoint(pixel_x=100.0, pixel_y=20.0)
    p_c = DataPoint(pixel_x=200.0, pixel_y=30.0)
    curve = Curve(name="Unsorted", color="#FF3B30", points=[p_a, p_b, p_c])
    state.curves.append(curve)

    manager = CommandManager()
    manager.execute(SortPointsByXCommand(state, curve.id, use_data_x=False))
    assert [p.id for p in curve.points] == [p_b.id, p_c.id, p_a.id]

    manager.undo()
    assert [p.id for p in curve.points] == [p_a.id, p_b.id, p_c.id]

    manager.redo()
    assert [p.id for p in curve.points] == [p_b.id, p_c.id, p_a.id]

    # Calibrated curve with reversed X axis: sorts by data_x rather than pixel_x.
    p_b.data_x, p_c.data_x, p_a.data_x = 30.0, 20.0, 10.0
    manager.execute(SortPointsByXCommand(state, curve.id, use_data_x=True))
    assert [p.data_x for p in curve.points] == [10.0, 20.0, 30.0]

    manager.undo()
    assert [p.data_x for p in curve.points] == [30.0, 20.0, 10.0]


def test_curve_commands_add_rename_delete() -> None:
    state = ProjectState()
    manager = CommandManager()

    c1 = Curve(name="Curve 1", color="#FF3B30")
    c2 = Curve(name="Curve 2", color="#007AFF")
    manager.execute(AddCurveCommand(state, c1))
    manager.execute(AddCurveCommand(state, c2))
    assert state.active_curve_id == c2.id

    manager.execute(RenameCurveCommand(state, c1.id, "  Baseline  "))
    assert c1.name == "Baseline"
    manager.undo()
    assert c1.name == "Curve 1"
    manager.redo()
    assert c1.name == "Baseline"

    with pytest.raises(ValueError):
        RenameCurveCommand(state, c1.id, "   ")

    manager.execute(DeleteCurveCommand(state, c2.id))
    assert [c.id for c in state.curves] == [c1.id]
    assert state.active_curve_id == c1.id

    manager.undo()
    assert [c.id for c in state.curves] == [c1.id, c2.id]
    assert state.active_curve_id == c2.id


def test_calibration_commands_sync_and_rollback() -> None:
    state = ProjectState()
    engine = MathEngine()
    curve = Curve(name="C1", color="#34C759", points=[DataPoint(100.0, 100.0)])
    state.curves.append(curve)

    manager = CommandManager()
    for pt in _sample_calibration().points:
        manager.execute(AddCalibrationPointCommand(state, pt, engine))

    assert engine.is_calibrated
    assert math.isclose(curve.points[0].data_x or 0.0, 5.0, rel_tol=1e-9)
    assert math.isclose(curve.points[0].data_y or 0.0, 5.0, rel_tol=1e-9)

    # Replacing an existing calibration point ID updates it in place.
    manager.execute(
        AddCalibrationPointCommand(
            state, CalibrationPoint("P2", 200.0, 200.0, 20.0, 0.0), engine
        )
    )
    assert math.isclose(curve.points[0].data_x or 0.0, 10.0, rel_tol=1e-9)

    # Undo restores previous calibration and recalculates points back to 5.0.
    manager.undo()
    assert math.isclose(curve.points[0].data_x or 0.0, 5.0, rel_tol=1e-9)

    # Invalid collinear update rolls back and does not enter undo history.
    collinear = AxisCalibration(
        points=[
            CalibrationPoint("P1", 0.0, 0.0, 0.0, 0.0),
            CalibrationPoint("P2", 10.0, 10.0, 5.0, 0.0),
            CalibrationPoint("P3", 20.0, 20.0, 0.0, 5.0),
        ]
    )
    with pytest.raises(SingularMatrixError):
        manager.execute(UpdateCalibrationCommand(state, collinear, engine))

    assert engine.is_calibrated
    assert state.calibration.is_complete
    assert math.isclose(curve.points[0].data_x or 0.0, 5.0, rel_tol=1e-9)


# ---------------------------------------------------------------------------
# ProjectService Tests
# ---------------------------------------------------------------------------


def test_project_service_save_and_load_round_trip(tmp_path: Path) -> None:
    service = ProjectService()
    curve = Curve(
        name="Voltage",
        color="#FF9500",
        points=[DataPoint(pixel_x=50.0, pixel_y=100.0, data_x=2.5, data_y=5.0)],
    )
    state = ProjectState(
        image_path="data/plot.png",
        calibration=_sample_calibration(),
        curves=[curve],
        active_curve_id=curve.id,
    )

    project_file = tmp_path / "nested" / "demo.digproj.json"
    written = service.save_project(state, project_file)
    assert written == project_file
    assert project_file.is_file()

    loaded = service.load_project(project_file)
    assert loaded == state


def test_project_service_handles_errors_and_invalid_active_curve(tmp_path: Path) -> None:
    service = ProjectService()

    with pytest.raises(ProjectFileError):
        service.load_project(tmp_path / "does_not_exist.json")

    malformed = tmp_path / "malformed.json"
    malformed.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ProjectFileError):
        service.load_project(malformed)

    wrong_root = tmp_path / "list_root.json"
    wrong_root.write_text("[]", encoding="utf-8")
    with pytest.raises(ProjectFileError):
        service.load_project(wrong_root)

    bad_schema = tmp_path / "bad_schema.json"
    bad_schema.write_text(json.dumps({"curves": "not_a_list"}), encoding="utf-8")
    with pytest.raises(ProjectFileError):
        service.load_project(bad_schema)

    # Dangling active_curve_id should gracefully reset to the first available curve.
    curve = Curve(name="Fallback", color="#FF3B30")
    dangling_state = ProjectState(curves=[curve], active_curve_id="non-existent-id")
    dangling_file = service.save_project(dangling_state, tmp_path / "dangling.json")
    loaded = service.load_project(dangling_file)
    assert loaded.active_curve_id == curve.id

    # Malformed path syntax should raise ProjectFileError cleanly instead of OSError.
    with pytest.raises(ProjectFileError):
        service.load_project("invalid|path*name?.json")


# ---------------------------------------------------------------------------
# ExportService Tests
# ---------------------------------------------------------------------------


def test_export_service_csv_excel_and_json(tmp_path: Path) -> None:
    service = ExportService()
    curves = [
        Curve(
            name="Curve:1/A*LongSheetNameBeyond31Characters",
            color="#FF3B30",
            points=[
                DataPoint(10.0, 20.0, 1.0, 2.0),
                DataPoint(30.0, 40.0, 3.0, 4.0),
            ],
        ),
        Curve(
            name="Curve:1/A*LongSheetNameBeyond31Characters",
            color="#007AFF",
            points=[DataPoint(50.0, 60.0, 5.0, 6.0)],
        ),
    ]

    csv_path = service.export_data(curves, tmp_path / "exports" / "out.csv", "csv")
    df = pd.read_csv(csv_path)
    assert list(df.columns) == [
        "curve_name",
        "point_index",
        "pixel_x",
        "pixel_y",
        "data_x",
        "data_y",
    ]
    assert len(df) == 3

    xlsx_path = service.export_data(curves, tmp_path / "exports" / "out.xlsx", "xlsx")
    workbook = openpyxl.load_workbook(xlsx_path)
    assert len(workbook.sheetnames) == 2
    assert all(len(name) <= 31 for name in workbook.sheetnames)
    assert workbook.sheetnames[0] != workbook.sheetnames[1]

    json_path = service.export_data(curves, tmp_path / "exports" / "out.json", "json")
    exported = json.loads(json_path.read_text(encoding="utf-8"))
    assert exported["exported_curves"] == 2
    assert exported["total_points"] == 3
    assert len(exported["curves"][0]["points"]) == 2


def test_export_service_error_cases(tmp_path: Path) -> None:
    service = ExportService()
    empty_curve = Curve(name="Empty", color="#FF3B30")
    populated_curve = Curve(
        name="Valid", color="#007AFF", points=[DataPoint(1.0, 2.0, 3.0, 4.0)]
    )

    with pytest.raises(ExportError):
        service.export_csv([], tmp_path / "none.csv")

    with pytest.raises(ExportError):
        service.export_excel([empty_curve], tmp_path / "empty.xlsx")

    with pytest.raises(ExportError):
        service.export_data([populated_curve], tmp_path / "bad.xml", "xml")
