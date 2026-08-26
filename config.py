import os
import re

from dotenv import load_dotenv

load_dotenv()

STEPSTONE_EMAIL = os.getenv("STEPSTONE_EMAIL")
STEPSTONE_PASSWORD = os.getenv("STEPSTONE_PASSWORD")
TARGET_ROLE = os.getenv("STEPSTONE_TARGET_ROLE", "Software System Test Engineer")
DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"
HEADLESS = os.getenv("HEADLESS", "true").lower() == "true"

CV_PDF_PATH = os.getenv("CV_PDF_PATH", "")
MAX_PAGES = int(os.getenv("MAX_PAGES", "2"))
MAX_APPLICATIONS = int(os.getenv("MAX_APPLICATIONS", "10"))

# ── URLs ─────────────────────────────────────────────────────────────────────
# Le header StepStone n'expose aucun lien "Log in" (uniquement "Sign up"),
# il faut donc attaquer la page de connexion directement.
STEPSTONE_BASE_URL = "https://www.stepstone.de/"
STEPSTONE_LOGIN_URL = "https://www.stepstone.de/candidate/login"

# `/en/jobs?keywords=...` renvoie "Error - Access denied" : on utilise les slugs.
SEARCH_URL_TEMPLATE = "https://www.stepstone.de/jobs/{slug}"
SEARCH_FALLBACK_TEMPLATE = "https://www.stepstone.de/5/ergebnisliste.html?ke={query}"

COOKIES_FILE = "stepstone_cookies.json"
APPLIED_FILE = "stepstone_applied.json"
EXTERNAL_FILE = "stepstone_external.json"

SEARCH_KEYWORDS = [
    "Software Test Engineer",
    "System Test Engineer",
    "Test Engineer",
    "Embedded Software Test",
    "Automotive Test Engineer",
    "Validation Engineer",
    "QA Engineer Automotive",
    "HIL Test Engineer",
]

ACCEPT_KEYWORDS = [
    "test", "testing", "tester", "validation", "verifikation", "verification",
    "qa", "quality", "hil", "embedded", "automotive", "system", "ingenieur",
]

REJECT_KEYWORDS = [
    "intern", "stage", "praktik", "werkstudent", "junior", "trainee", "ausbildung",
    "data scientist", "frontend", "backend developer", "python developer",
    "full stack developer", "devops", "product owner", "security engineer",
    "cloud engineer", "sales", "vertrieb",
]


def slugify(keyword: str) -> str:
    """'Software Test Engineer' -> 'software-test-engineer' (format d'URL StepStone)."""
    slug = keyword.lower().strip()
    slug = slug.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    return slug.strip("-")
