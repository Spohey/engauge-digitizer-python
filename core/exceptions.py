"""Custom exception hierarchy for the Engauge Digitizer Clone."""

from __future__ import annotations


class DigitizerError(Exception):
    """Base exception for all domain and service errors in the application."""


class CalibrationError(DigitizerError):
    """Raised when axis calibration is incomplete, invalid, or violates scale rules."""


class SingularMatrixError(CalibrationError):
    """Raised when calibration points are collinear or yield a singular transform matrix."""


class ImageProcessingError(DigitizerError):
    """Raised when loading, decoding, or analyzing a plot image fails."""


class ProjectFileError(DigitizerError):
    """Raised when saving, loading, or validating a project file fails."""


class ExportError(DigitizerError):
    """Raised when exporting digitized data to CSV, XLSX, or JSON fails."""
