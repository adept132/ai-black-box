import pytest
from playwright.sync_api import sync_playwright


@pytest.fixture(scope="session")
def edge():
    with sync_playwright() as engine:
        browser = engine.chromium.launch(channel="msedge")
        yield browser
        browser.close()


@pytest.fixture
def new_page(edge):
    """Share the Edge process, never the viewport, storage or event listeners."""
    pages = []

    def create(**options):
        page = edge.new_page(**options)
        pages.append(page)
        page.set_default_timeout(10000)
        page.set_default_navigation_timeout(15000)
        return page

    yield create
    for tab in pages:
        if not tab.is_closed():
            tab.close()


@pytest.fixture
def page(new_page):
    return new_page()
