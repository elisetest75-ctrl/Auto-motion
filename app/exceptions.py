class PipelineError(Exception):
    """Base pipeline exception."""


class MissingArtifactError(PipelineError):
    """Raised when a required artifact is missing."""


class ValidationError(PipelineError):
    """Raised when model output validation fails."""


class GeminiAPIError(PipelineError):
    """Raised when Gemini API request fails."""

