"""Select a single diagnostic window before inference, with a full-budget fallback."""

from blind_context import initial
from context_supplement import SourceView


def select(documents, terms, diagnostic):
    spans = list(initial(documents, terms, 4000))
    view = SourceView(documents, spans, diagnostic)
    for path, lines in view.frames.items():
        for line in lines:
            request = dict(fact="location", path=path, line=line + 1)
            part = view.supplement(
                dict(
                    status="empty", empty_reason="need_context", context_request=request
                )
            )
            if part.span:
                return [*spans, part.span], True
    return list(initial(documents, terms, 6000)), False
