"""Use the installed HA HTTP view so schema tests follow its actual serializer."""

from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.data_entry_flow import FlowManagerIndexView


def form_fields(schema):
    """Render a form without starting the flow manager or an HTTP server."""
    view = FlowManagerIndexView(None)
    return view._prepare_result_json({"type": FlowResultType.FORM, "data_schema": schema})["data_schema"]
