"""WITNESS event-driven avatar expression package."""

from .controller import EMOTION_PROFILES, ExpressionState, SUPPORTED_EMOTIONS, parse_expression_tag, state_for_emotion

__all__ = [
    "EMOTION_PROFILES",
    "ExpressionState",
    "SUPPORTED_EMOTIONS",
    "parse_expression_tag",
    "state_for_emotion",
]
