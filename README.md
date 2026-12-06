# LANDZE LEGAL MANAGER — MVP

Application web de gestion d'étude d'huissier de justice pour le cabinet de Maître Edgard LANDZE (Brazzaville, Congo).

## Fonctionnalités incluses
- Connexion et profils (Administrateur, Huissier, Secrétariat, Comptable, Client)
- Tableau de bord
- Répertoire clients
- Dossiers judiciaires et fiche détaillée
- Registre des actes d'huissier
- Missions et planning
- Encaissements/décaissements en FCFA
- Comptes du personnel
- Archives avec dépôt et téléchargement de fichiers
- Portail client : consultation des dossiers liés à son adresse e-mail
- Historique simple des actions (journal technique)

## Prérequis
- Python 3.10 ou plus récent
- pip

## Installation locale (Windows PowerShell)
1. Décompresser le ZIP.
2. Ouvrir PowerShell dans le dossier `LANDZE_LEGAL_MANAGER`.
3. Créer un environnement :
   `py -m venv .venv`
4. L'activer :
   `.\.venv\Scripts\Activate.ps1`
   Si Windows bloque le script : `Set-ExecutionPolicy -Scope Process Bypass`
5. Installer :
   `pip install -r requirements.txt`
6. Définir une clé secrète :
   `$env:SECRET_KEY = "remplacer-par-une-longue-cle-aleatoire"`
7. Lancer :
   `python app.py`
8. Ouvrir `http://127.0.0.1:5000`

## Installation Linux / macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
python app.py
```

## Comptes de démonstration initiaux
| Profil | Identifiant | Mot de passe initial |
|---|---|---|
| Maître / Administrateur | maitre | Landze@2026! |
| Secrétariat | secretariat | Secretariat@2026! |
| Huissier | huissier | Huissier@2026! |
| Comptable | comptable | Comptable@2026! |
| Client démo | client | Client@2026! |

**IMPORTANT :** modifier immédiatement les cinq mots de passe après la première connexion. Les comptes sont créés au premier démarrage.

## Déploiement cloud (exemple avec Render)
1. Créer un dépôt Git privé et y pousser le contenu du dossier.
2. Créer un service Web Python sur Render en reliant ce dépôt.
3. Build command : `pip install -r requirements.txt`
4. Start command : `gunicorn app:app`
5. Ajouter la variable d'environnement `SECRET_KEY` avec une valeur aléatoire longue.
6. Ajouter un disque persistant monté sur `/opt/render/project/src/instance` et adapter `DB_PATH` dans `app.py` à un chemin persistant, par exemple :
   `DB_PATH = os.path.join(os.environ.get("DATA_DIR", APP_DIR), "landze.db")`
   puis définir `DATA_DIR=/opt/render/project/src/instance`.
7. Ajouter aussi un stockage persistant pour `uploads/` ou migrer vers un stockage objet privé avant une utilisation réelle.

Le SQLite local est prévu pour le MVP et les tests. Pour plusieurs utilisateurs simultanés en production, migrer vers PostgreSQL et un stockage de fichiers privé et sauvegardé.

## Sécurité et limites à traiter avant production
- Changer tous les mots de passe de démonstration et définir une vraie `SECRET_KEY`.
- Activer HTTPS, sauvegardes automatiques chiffrées et supervision.
- Ajouter protection CSRF, limitation des tentatives de connexion, politique de mot de passe, MFA et journal d'audit complet.
- Vérifier finement toutes les autorisations et l'isolation des données client.
- Configurer stockage privé, antivirus et politique de conservation des pièces.
- Faire valider les modèles d'actes, les mentions obligatoires, les délais et les procédures par Maître Landze selon le droit applicable au Congo-Brazzaville.
- Ce MVP ne constitue pas un logiciel de procédure certifié et ne remplace pas la vérification juridique des actes.

## Sauvegarde locale
Arrêter l'application puis copier `landze.db` et le dossier `uploads/` vers un emplacement chiffré et sécurisé. Ne pas exposer ces fichiers publiquement.
