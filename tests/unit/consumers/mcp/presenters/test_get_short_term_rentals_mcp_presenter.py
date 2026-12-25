"""Tests of ``deweloperuch_mcp.consumers.mcp.presenters.get_short_term_rentals_mcp_presenter``."""

from deweloperuch_mcp.consumers.mcp.presenters import get_short_term_rentals_mcp_presenter as tool
from deweloperuch_mcp.consumers.shared import rental_views as views


def test_the_output_keeps_the_names_of_the_view() -> None:
    """D3: the MCP representation only describes and compacts the view."""
    for shown, view in (
        (tool.ShortTermRentalsResult, views.ShortTermRentalsView),
        (tool.RentalPlaceItem, views.RentalPlaceView),
        (tool.CountChangeItem, views.CountChangeView),
        (tool.RentalMeasurementItem, views.RentalMeasurementView),
    ):
        assert set(shown.model_fields) == set(view.model_fields)
