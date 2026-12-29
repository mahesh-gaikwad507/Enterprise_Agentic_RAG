"""OpenTelemetry spans printed to the console. Attributes carry IDs and timings, never content."""
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor

provider = TracerProvider(resource=Resource.create({"service.name": "rag-api"}))
provider.add_span_processor(SimpleSpanProcessor(
    ConsoleSpanExporter(formatter=lambda s: s.to_json(indent=None) + "\n")))
_tracer = provider.get_tracer("rag")


def span(name: str, **attributes):
    # Exceptions are not recorded: their messages can hold secrets or user text.
    return _tracer.start_as_current_span(
        name, attributes=attributes, record_exception=False, set_status_on_exception=False)
