"""The sources the app collects from. A new source is one entry here."""

from app.config import settings
from app.sources.base import Source
from app.sources.company_boards import CompanyBoardsSource
from app.sources.glassdoor import parser as glassdoor
from app.sources.gmail_alerts import GmailAlertSource
from app.sources.gupy import GupySource
from app.sources.himalayas import HimalayasSource
from app.sources.indeed import parser as indeed
from app.sources.linkedin import parser as linkedin
from app.sources.solides import SolidesSource
from app.sources.weworkremotely import WeWorkRemotelySource


def active_sources() -> dict[str, Source]:
    return {
        "himalayas": HimalayasSource(delay=settings.sync_request_delay),
        "gupy": GupySource(delay=settings.sync_request_delay),
        "solides": SolidesSource(delay=settings.sync_request_delay),
        "weworkremotely": WeWorkRemotelySource(delay=settings.sync_request_delay),
        "empresas": CompanyBoardsSource(),
        "linkedin": GmailAlertSource(
            "linkedin", "LinkedIn", settings.gmail_linkedin_senders, linkedin.parse
        ),
        "glassdoor": GmailAlertSource(
            "glassdoor", "Glassdoor", settings.gmail_glassdoor_senders, glassdoor.parse
        ),
        "indeed": GmailAlertSource("indeed", "Indeed", settings.gmail_indeed_senders, indeed.parse),
    }
