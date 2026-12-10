"""The sources the app collects from. A new source is one entry here."""

from app.config import settings
from app.sources.base import Source
from app.sources.company_boards import CompanyBoardsSource
from app.sources.himalayas import HimalayasSource


def active_sources() -> dict[str, Source]:
    return {
        "himalayas": HimalayasSource(delay=settings.sync_request_delay),
        "empresas": CompanyBoardsSource(),
    }
