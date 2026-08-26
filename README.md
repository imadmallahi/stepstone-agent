# StepStone Auto Apply

Projet Python pour automatiser la recherche et la candidature sur StepStone à partir d'un profil ciblé en Software/System Test Engineer.

## Objectif

- Rechercher des offres StepStone en fonction de mots-clés comme :
  - `Software Test Engineer`
  - `Test Engineer`
  - `Embedded Software Test`
  - `Automotive Test Engineer`
  - `System Test Engineer`
- Filtrer les offres pertinentes pour les profils automotive / embedded / system test.
- Générer un message de motivation personnalisé à partir du CV fourni.
- Postuler automatiquement dans un mode sécurisé avec `DRY_RUN=true` par défaut.

## Structure

```text
stepstone_auto_apply/
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
├── app.py
├── config.py
├── cv_builder.py
├── stepstone_agent.py
├── utils.py
├── data/
│   └── cv.txt
└── logs/
```

## Installation

```bash
cd /Users/polpo/Code Projets/free-work/stepstone_auto_apply
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## Configuration

Complétez le fichier `.env` avec vos identifiants StepStone et le rôle cible.

Exemple :

```env
STEPSTONE_EMAIL=votre_email@example.com
STEPSTONE_PASSWORD=votre_mot_de_passe
STEPSTONE_TARGET_ROLE="Software System Test Engineer"
DRY_RUN=true
HEADLESS=true
CV_PDF_PATH=
MAX_PAGES=2
MAX_APPLICATIONS=10
```

| Variable | Rôle |
|---|---|
| `DRY_RUN` | `true` : tout est simulé sauf l'ouverture du formulaire et l'envoi |
| `MAX_PAGES` | Nombre de pages de résultats parcourues par mot-clé |
| `MAX_APPLICATIONS` | Plafond de candidatures par cycle |
| `CV_PDF_PATH` | CV PDF téléversé dans le formulaire (optionnel) |

## Lancer le bot

```bash
python app.py
```

## Sélecteurs StepStone (validés le 26/08/2026)

Le site bascule entre l'allemand et l'anglais d'une session à l'autre : tous les
sélecteurs ciblent des `data-testid`, jamais du texte.

| Étape | Sélecteur |
|---|---|
| Bandeau cookies | `//button[contains(.,'Accept All')]` / `Alle akzeptieren` — **bloque tous les clics tant qu'il n'est pas fermé** |
| Page de login | `https://www.stepstone.de/candidate/login` — le header n'a **aucun** lien « Log in », seulement « Sign up » |
| Champ email | `input[data-testid='email-input']` |
| Champ mot de passe | `input[data-testid='password-input']` |
| Bouton connexion | `button[data-testid='login-submit-btn']` — `//button[@type='submit']` matcherait « Jobs finden » |
| Recherche | `https://www.stepstone.de/jobs/<slug>` — `?keywords=` renvoie *Access denied* |
| Carte d'offre | `[data-testid='job-item']` |
| Lien de l'offre | `a[href*='/stellenangebote']` — le premier `<a>` pointe vers la page société |
| Bouton candidature | `button[data-testid='harmonised-apply-button']` (libellé « Ich bin interessiert ») |

## Notes

- `DRY_RUN=true` s'arrête **avant** d'ouvrir le formulaire : aucune candidature n'est envoyée.
- Les cookies de session sont réutilisés (`stepstone_cookies.json`) pour éviter de relogger à chaque cycle.
- `stepstone_applied.json` empêche de postuler deux fois à la même offre ; il n'est pas alimenté en `DRY_RUN`.
- Le projet est conçu pour être étendu avec une logique d'IA ou un moteur de prompt plus avancé.
