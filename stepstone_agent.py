from __future__ import annotations

import json
import logging
import os
import random
import time
from pathlib import Path
from urllib.parse import quote

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

from config import (
    ACCEPT_KEYWORDS, APPLIED_FILE, COOKIES_FILE, CV_PDF_PATH, DRY_RUN, EXTERNAL_FILE,
    HEADLESS,
    MAX_APPLICATIONS, MAX_PAGES, REJECT_KEYWORDS, SEARCH_FALLBACK_TEMPLATE,
    SEARCH_KEYWORDS, SEARCH_URL_TEMPLATE, STEPSTONE_EMAIL, STEPSTONE_LOGIN_URL,
    STEPSTONE_PASSWORD, slugify,
)
from cv_builder import CVProfile
from utils import ensure_directories, load_cv_text

ensure_directories()
ROOT = Path(__file__).resolve().parent

# ── Logging : console INFO + fichier INFO + fichier DEBUG ────────────────────
logger = logging.getLogger("stepstone")
logger.setLevel(logging.DEBUG)
logger.propagate = False
_fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
for _handler, _level, _target in (
    (logging.FileHandler(ROOT / "logs" / "stepstone.log", encoding="utf-8"), logging.INFO, None),
    (logging.FileHandler(ROOT / "logs" / "stepstone_debug.log", encoding="utf-8"), logging.DEBUG, None),
    (logging.StreamHandler(), logging.INFO, None),
):
    _handler.setLevel(_level)
    _handler.setFormatter(_fmt)
    logger.addHandler(_handler)

# ── Sélecteurs validés sur le site le 26/08/2026 ─────────────────────────────
CONSENT_SELECTORS = [
    "//button[normalize-space()='Accept All']",
    "//button[contains(., 'Alle akzeptieren')]",
    "//button[contains(., 'Accept All')]",
    "//button[contains(., 'Akzeptieren')]",
    "//button[contains(., 'Zustimmen')]",
]
# La langue de l'interface bascule DE/EN d'une session à l'autre :
# on cible les data-testid, jamais le texte.
EMAIL_SELECTORS = ["input[data-testid='email-input']", "input[name='email'][type='email']"]
PASSWORD_SELECTORS = ["input[data-testid='password-input']", "input[name='password']"]
LOGIN_SUBMIT_SELECTORS = [
    "button[data-testid='login-submit-btn']",
    "button[data-testid='login-submit-button']",
]
# Connecte, la page melange 25 vrais resultats et ~100 cartes de recommandation
# ("Entdecke Jobs, die zu deiner Erfahrung passen"). On se limite a la liste
# de resultats, sinon le mot-cle recherche ne pilote plus rien.
JOB_CARD_SELECTOR = ("[data-testid='resultlist-flex-container'] [data-testid='job-item'], "
                     "[data-at='resultlist-flex-container'] [data-testid='job-item']")
JOB_CARD_FALLBACK_SELECTOR = "[data-testid='job-item']"
# Le premier <a> d'une carte pointe vers la page société (/cmp/...), pas vers l'offre.
JOB_LINK_SELECTOR = "a[href*='/stellenangebote']"
APPLY_BUTTON_SELECTORS = [
    "//button[@data-testid='harmonised-apply-button']",
    "//a[@data-testid='harmonised-apply-button']",
    "//button[@data-testid='apply-button']",
    "//button[contains(., 'Jetzt bewerben')]",
    "//button[contains(., 'Bewerben')]",
    "//button[contains(., 'Apply now')]",
    "//button[contains(., 'Apply')]",
]
# Offre "externe" : StepStone renvoie vers le site de l'entreprise, la candidature
# ne se fait PAS sur stepstone.de. Detecte via l'URL apres le clic.
EXTERNAL_URL_MARKERS = ["/application/external/", "continuetocompanysite"]
EXTERNAL_TEXT_MARKERS = ["du musst dich direkt bewerben", "you need to apply directly"]

ALREADY_APPLIED_MARKERS = [
    "beworben", "bewerbung gesendet", "bewerbung verschickt",
    "already applied", "application sent", "du hast dich beworben",
]


class StepStoneAgent:
    def __init__(self):
        self.cv_profile = CVProfile(load_cv_text())
        self.applied = self._load_applied()
        self.external = self._load_external()
        self.sent = 0
        self.driver = self._build_driver()

    # ── Persistance anti-doublon ─────────────────────────────────────────────
    def _load_applied(self) -> set:
        try:
            with open(ROOT / APPLIED_FILE, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except (FileNotFoundError, json.JSONDecodeError):
            return set()

    def _save_applied(self):
        with open(ROOT / APPLIED_FILE, "w", encoding="utf-8") as f:
            json.dump(sorted(self.applied), f, indent=2, ensure_ascii=False)

    def _load_external(self) -> set:
        try:
            with open(ROOT / EXTERNAL_FILE, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except (FileNotFoundError, json.JSONDecodeError):
            return set()

    def _save_external(self):
        with open(ROOT / EXTERNAL_FILE, "w", encoding="utf-8") as f:
            json.dump(sorted(self.external), f, indent=2, ensure_ascii=False)

    # ── Driver ───────────────────────────────────────────────────────────────
    def _build_driver(self):
        options = Options()
        if HEADLESS:
            options.add_argument("--headless=new")
            logger.info("Mode headless active")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)
        options.add_argument("--log-level=3")
        driver = webdriver.Chrome(options=options)
        driver.execute_cdp_cmd(
            "Page.addScriptToEvaluateOnNewDocument",
            {"source": "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"},
        )
        return driver

    def _click(self, element):
        """Clic JS : le clic natif est intercepte par les overlays StepStone."""
        self.driver.execute_script("arguments[0].click();", element)

    def _find_first(self, selectors, by=By.CSS_SELECTOR, timeout=6, clickable=False):
        """Essaie une cascade de selecteurs et renvoie le premier qui matche."""
        condition = EC.element_to_be_clickable if clickable else EC.presence_of_element_located
        for selector in selectors:
            try:
                element = WebDriverWait(self.driver, timeout).until(condition((by, selector)))
                logger.debug(f"Selecteur retenu: {selector}")
                return element, selector
            except TimeoutException:
                continue
        return None, None

    def _close_extra_tabs(self, main_tab):
        """StepStone ouvre un onglet pour les offres externes : sans ca ils s'empilent."""
        for handle in list(self.driver.window_handles):
            if handle != main_tab:
                try:
                    self.driver.switch_to.window(handle)
                    self.driver.close()
                except Exception:
                    pass
        try:
            self.driver.switch_to.window(main_tab)
        except Exception:
            pass

    def _dump_state(self, context):
        logger.debug(f"[{context}] URL={self.driver.current_url}")
        logger.debug(f"[{context}] TITLE={self.driver.title}")
        try:
            body = self.driver.find_element(By.TAG_NAME, "body").text
            logger.debug(f"[{context}] BODY(800)={body[:800]}")
        except Exception:
            pass

    # ── Bandeau cookies : bloquait tous les clics (cause du crash initial) ───
    def accept_cookies(self) -> bool:
        # Sonde instantanee : derouler la cascade sur une page sans bandeau coutait
        # 5 selecteurs x 5 s = 25 s a chaque navigation.
        visible = self.driver.execute_script(
            "var n=document.querySelector('#explicit_consent,[id*=consent],[class*=consent]');"
            "return !!(n && n.offsetParent !== null);"
        )
        if not visible:
            logger.debug("Pas de banniere cookies sur cette page")
            return False
        element, selector = self._find_first(CONSENT_SELECTORS, by=By.XPATH, timeout=4, clickable=True)
        if element is None:
            logger.debug("Banniere detectee mais aucun bouton d'acceptation reconnu")
            return False
        self._click(element)
        logger.info(f"Banniere cookies acceptee ({selector})")
        time.sleep(2)
        return True

    # ── Login ────────────────────────────────────────────────────────────────
    def _is_logged_in(self) -> bool:
        return "login" not in self.driver.current_url.lower()

    def login(self) -> bool:
        if not STEPSTONE_EMAIL or not STEPSTONE_PASSWORD:
            logger.error("Identifiants StepStone manquants dans .env")
            return False

        self.driver.get(STEPSTONE_LOGIN_URL)
        time.sleep(5)
        self.accept_cookies()

        # Reutilisation des cookies de session
        cookie_path = ROOT / COOKIES_FILE
        if cookie_path.exists():
            try:
                for cookie in json.load(open(cookie_path, encoding="utf-8")):
                    try:
                        self.driver.add_cookie(cookie)
                    except Exception:
                        pass
                self.driver.refresh()
                time.sleep(5)
                if self._is_logged_in():
                    logger.info("Connexion par cookies reussie")
                    return True
                logger.info("Cookies expires, reconnexion par formulaire")
            except Exception as e:
                logger.warning(f"Lecture des cookies impossible: {e}")

        try:
            email_field, _ = self._find_first(EMAIL_SELECTORS, timeout=15)
            if email_field is None:
                logger.error("Champ email introuvable")
                self._dump_state("login-email")
                return False
            email_field.clear()
            email_field.send_keys(STEPSTONE_EMAIL)
            time.sleep(1)

            password_field, _ = self._find_first(PASSWORD_SELECTORS, timeout=10)
            if password_field is None:
                logger.error("Champ mot de passe introuvable")
                self._dump_state("login-password")
                return False
            password_field.clear()
            password_field.send_keys(STEPSTONE_PASSWORD)
            time.sleep(1)

            # //button[@type='submit'] matcherait "Jobs finden" (barre de recherche).
            submit, selector = self._find_first(LOGIN_SUBMIT_SELECTORS, timeout=10, clickable=True)
            if submit is None:
                logger.error("Bouton de connexion introuvable")
                self._dump_state("login-submit")
                return False
            logger.debug(f"Bouton de connexion: {selector}")
            self._click(submit)
            time.sleep(10)

            if self._is_logged_in():
                logger.info(f"Connexion reussie -> {self.driver.current_url}")
                try:
                    json.dump(self.driver.get_cookies(), open(cookie_path, "w", encoding="utf-8"))
                    logger.info("Cookies de session sauvegardes")
                except Exception as e:
                    logger.debug(f"Sauvegarde cookies impossible: {e}")
                return True

            logger.error("Connexion echouee, toujours sur la page de login")
            self._dump_state("login-failed")
            return False
        except Exception as e:
            logger.error(f"Erreur de connexion: {type(e).__name__}: {e}")
            self._dump_state("login-exception")
            return False

    # ── Recherche ────────────────────────────────────────────────────────────
    def search_jobs(self, keyword: str, page: int = 1) -> int:
        url = SEARCH_URL_TEMPLATE.format(slug=slugify(keyword))
        if page > 1:
            url += f"?page={page}"
        self.driver.get(url)
        time.sleep(6)
        self.accept_cookies()
        count = len(self.driver.find_elements(By.CSS_SELECTOR, JOB_CARD_SELECTOR))
        if count == 0:
            broad = len(self.driver.find_elements(By.CSS_SELECTOR, JOB_CARD_FALLBACK_SELECTOR))
            if broad:
                logger.warning(f"Liste de resultats introuvable ({broad} cartes hors liste "
                               f"detectees) — structure de page modifiee ?")

        if count == 0 and page == 1:
            fallback = SEARCH_FALLBACK_TEMPLATE.format(query=quote(keyword))
            logger.warning(f"0 offre sur {url} — repli sur {fallback}")
            self.driver.get(fallback)
            time.sleep(6)
            self.accept_cookies()
            count = len(self.driver.find_elements(By.CSS_SELECTOR, JOB_CARD_SELECTOR))

        logger.info(f"Recherche '{keyword}' page {page}: {count} offres | {self.driver.current_url}")
        if count == 0:
            self._dump_state(f"search-{keyword}-p{page}")
        return count

    def extract_jobs(self) -> list:
        jobs = self.driver.execute_script(
            """
            var cards = document.querySelectorAll(arguments[0]);
            var out = [];
            for (var i = 0; i < cards.length; i++) {
                var a = cards[i].querySelector(arguments[1]);
                if (!a || !a.href) continue;
                out.push({
                    title: (a.innerText || a.textContent || '').trim().substring(0, 140),
                    link: a.href.split('?')[0]
                });
            }
            return out;
            """,
            JOB_CARD_SELECTOR,
            JOB_LINK_SELECTOR,
        )
        seen, unique = set(), []
        for job in jobs:
            if job["link"] not in seen and job["title"]:
                seen.add(job["link"])
                unique.append(job)
        logger.info(f"{len(unique)} offres extraites")
        return unique

    # ── Filtrage ─────────────────────────────────────────────────────────────
    def is_relevant(self, title: str) -> bool:
        low = title.lower()
        for word in REJECT_KEYWORDS:
            if word in low:
                logger.info(f"Ignoree (mot-cle rejete '{word}'): {title[:70]}")
                return False
        if not any(word in low for word in ACCEPT_KEYWORDS):
            logger.info(f"Ignoree (hors scope): {title[:70]}")
            return False
        return True

    # ── Candidature ──────────────────────────────────────────────────────────
    def apply_to_job(self, job: dict) -> bool:
        title, link = job.get("title", ""), job.get("link", "")
        if not title or not link:
            return False
        if link in self.applied:
            logger.info(f"Deja traitee (skip): {title[:70]}")
            return False
        if link in self.external:
            logger.info(f"Offre externe connue (skip): {title[:70]}")
            return False
        if not self.is_relevant(title):
            return False

        logger.info(f"Offre retenue: {title[:80]}")
        try:
            self.driver.get(link)
            time.sleep(6)
            self.accept_cookies()

            body = self.driver.find_element(By.TAG_NAME, "body").text.lower()
            for marker in ALREADY_APPLIED_MARKERS:
                if marker in body:
                    logger.info(f"Candidature deja envoyee sur cette offre ({marker})")
                    self.applied.add(link)
                    self._save_applied()
                    return False

            apply_button, selector = self._find_first(
                APPLY_BUTTON_SELECTORS, by=By.XPATH, timeout=8, clickable=True
            )
            if apply_button is None:
                logger.warning("Bouton de candidature introuvable (offre externe ?)")
                self._dump_state("apply-button")
                return False
            logger.info(f"Bouton de candidature trouve: {selector} "
                        f"(libelle: '{apply_button.text.strip()[:40]}')")

            cover = self.cv_profile.build_cover_letter(title)
            logger.debug(f"Lettre generee ({len(cover)} chars): {cover[:120]}...")

            if DRY_RUN:
                logger.info("DRY_RUN actif : formulaire NON ouvert, aucune candidature envoyee")
                return True

            main_tab = self.driver.current_window_handle
            self._click(apply_button)
            time.sleep(7)
            if len(self.driver.window_handles) > 1:
                self.driver.switch_to.window(self.driver.window_handles[-1])
                time.sleep(3)
            self._dump_state("apply-after-click")

            # ── Offre externe : on s'arrete la ────────────────────────────────
            url_low = self.driver.current_url.lower()
            body_low = self.driver.find_element(By.TAG_NAME, "body").text.lower()
            if (any(m in url_low for m in EXTERNAL_URL_MARKERS)
                    or any(m in body_low for m in EXTERNAL_TEXT_MARKERS)):
                logger.info("Offre EXTERNE : la candidature se fait sur le site de "
                            "l'entreprise, impossible a automatiser — on passe")
                self.external.add(link)
                self._save_external()
                self._close_extra_tabs(main_tab)
                return False

            if CV_PDF_PATH and os.path.exists(CV_PDF_PATH):
                cv_input, _ = self._find_first(
                    ["input[type='file'][accept*='pdf']", "input[type='file']"], timeout=5
                )
                if cv_input is not None:
                    cv_input.send_keys(CV_PDF_PATH)
                    logger.info(f"CV televerse: {CV_PDF_PATH}")
                    time.sleep(3)

            textarea, _ = self._find_first(
                ["textarea[data-testid*='cover']", "textarea[name*='cover']",
                 "textarea[name*='message']", "textarea"], timeout=5
            )
            if textarea is not None:
                textarea.clear()
                textarea.send_keys(cover)
                logger.info("Lettre de motivation remplie")
                time.sleep(1)

            submit, submit_selector = self._find_first(
                ["//button[@data-testid='apply-submit-button']",
                 "//button[contains(., 'Bewerbung senden')]",
                 "//button[contains(., 'Jetzt bewerben')]",
                 "//button[contains(., 'Send application')]",
                 "//button[@type='submit']"],
                by=By.XPATH, timeout=8, clickable=True,
            )
            if submit is None:
                logger.warning("Bouton d'envoi introuvable, candidature non finalisee")
                self._dump_state("apply-submit")
                return False

            logger.info(f"Envoi de la candidature ({submit_selector})")
            self._click(submit)
            time.sleep(6)

            after = self.driver.find_element(By.TAG_NAME, "body").text.lower()
            if any(w in after for w in ["danke", "erfolgreich", "gesendet", "thank", "success"]):
                logger.info("Candidature confirmee par le site")
            else:
                logger.info("Candidature envoyee (pas de confirmation explicite)")
            self._close_extra_tabs(main_tab)
            return True

        except Exception as e:
            logger.error(f"Erreur sur '{title[:60]}': {type(e).__name__}: {e}")
            logger.debug("Detail:", exc_info=True)
            return False

    # ── Orchestration ────────────────────────────────────────────────────────
    def run(self):
        logger.info("=" * 60)
        logger.info(f"Demarrage du bot StepStone | DRY_RUN={DRY_RUN} | HEADLESS={HEADLESS}")
        logger.info(f"{len(self.applied)} offres deja traitees en memoire")

        if not self.login():
            logger.error("Connexion impossible, arret du cycle")
            return

        for keyword in SEARCH_KEYWORDS:
            if self.sent >= MAX_APPLICATIONS:
                logger.info(f"Plafond de {MAX_APPLICATIONS} candidatures atteint")
                break
            for page in range(1, MAX_PAGES + 1):
                try:
                    if self.search_jobs(keyword, page) == 0:
                        break
                    jobs = self.extract_jobs()
                except Exception as e:
                    logger.warning(f"Recherche '{keyword}' p{page} en echec: {e}")
                    break

                for job in jobs:
                    if self.sent >= MAX_APPLICATIONS:
                        break
                    try:
                        if self.apply_to_job(job):
                            self.sent += 1
                            if not DRY_RUN:
                                # En DRY_RUN on ne marque rien : sinon le premier vrai
                                # run sauterait toutes les offres deja "simulees".
                                self.applied.add(job["link"])
                                self._save_applied()
                            time.sleep(random.uniform(5, 9))
                        else:
                            time.sleep(random.uniform(1, 2))
                    except Exception as e:
                        logger.warning(f"Offre ignoree apres erreur: {type(e).__name__}: {e}")
                        continue
                time.sleep(3)

        logger.info(f"Cycle termine: {self.sent} candidature(s) traitee(s) | "
                    f"{len(self.external)} offre(s) externe(s) ignoree(s)")

    def close(self):
        try:
            self.driver.quit()
        except Exception:
            pass
