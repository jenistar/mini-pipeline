# Mini pipeline de transactions financières

Projet  Python. Une pipeline locale qui génère des fichiers
CSV de transactions financières, les charge, calcule des agrégats et insère
le tout dans une base SQLite.

## Installation

Prérequis : Python 3.12 ou plus récent.

```
git clone https://github.com/jenistar/mini-pipeline.git
cd mini-pipeline
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # macOS / Linux
pip install -r requirements.txt
```

Les seules dépendances installées sont pytest et mypy, conformément au sujet.
Tout le reste vient de la bibliothèque standard (csv, sqlite3, hashlib,
decimal, random).

## Commandes

À lancer depuis la racine du projet :

```
python main.py          # lance la pipeline complète
pytest                  # lance les 21 tests
mypy src/ tests/        # vérifie le typage
```

La pipeline génère 3 fichiers CSV dans data/ (5 à 10 transactions chacun,
reproductibles grâce à la graine 42), crée la base pipeline.db si besoin,
puis charge, traite et insère chaque fichier du dossier. Code de retour :
0 si tout est passé, 1 si au moins un fichier a échoué.

## Structure du projet

```
src/generation.py     étape 1 : génération des CSV
src/traitement.py     étape 2 : chargement et fonctions de traitement pures
src/persistance.py    étapes 3 et 7 : SQLite, insertion atomique, retry
src/pipeline.py       étape 4 : orchestration, idempotence, code de retour
main.py               point d'entrée
tests/                tests unitaires, d'intégration, d'échec et de retry
```

## Schéma de la base

```
fichiers(id, nom, empreinte UNIQUE, date_traitement)
transactions(id, fichier_id -> fichiers.id, datetime_transaction,
             iban_origine, pays_source, banque_source, iban_destinataire,
             pays_destinataire, montant_centimes, devise, gros_montant)
totaux_iban_origine(fichier_id -> fichiers.id, iban, total_centimes)
totaux_banque_source(fichier_id -> fichiers.id, banque, total_centimes)
totaux_iban_destinataire(fichier_id -> fichiers.id, iban, total_centimes)
```

Les clés étrangères sont activées à chaque connexion (PRAGMA foreign_keys = ON),
car SQLite ne les applique pas par défaut. Les montants sont stockés en
centimes entiers pour éviter les erreurs d'arrondi des flottants ; dans le
code Python, ils sont manipulés en decimal.Decimal. La colonne gros_montant
(0 ou 1) marque les transactions dont le montant dépasse 5000.


## ⚙️ Mini Pipeline – Financial Transactions ETL

**Technologies :** Python · CSV · SQLite · SHA-256 · pytest · mypy

Développement d'un pipeline ETL permettant de générer, charger, valider et traiter des transactions financières.


## 🏗️ Architecture du pipeline

Voici l'architecture générale de mon pipeline ETL :

![Architecture du Mini Pipeline ETL](assets/Mini pipeline de transactions financières.png)

### 🔄 Pipeline Workflow

1. **Extract** : génération et lecture des fichiers CSV.
2. **Validate** : vérification des données et des formats.
3. **Transform** : nettoyage et calcul des agrégats financiers.
4. **Deduplicate** : identification des fichiers grâce à SHA-256.
5. **Load** : stockage des transactions dans SQLite.
6. **Test** : validation avec pytest et mypy.




## Stratégie pour les lignes invalides : rejet global

Une ligne invalide (colonne manquante ou vide, montant non numérique, date
illisible) fait échouer le fichier entier. Rien de ce fichier n'est inséré,
pas même ses lignes valides. Ce choix est cohérent avec l'insertion atomique
de l'étape 3 (un fichier est tout ou rien) et avec le comportement d'échec
de l'étape 6 (code de retour non nul, base laissée propre). Un fichier
corrigé puis redéposé change de contenu, donc d'empreinte : il est alors
traité normalement.

## Idempotence

Chaque fichier est identifié par l'empreinte SHA-256 de son contenu,
enregistrée dans la table fichiers sous contrainte UNIQUE. Avant traitement,
la pipeline vérifie si cette empreinte est déjà en base et ignore le fichier
le cas échéant. Le nom du fichier ne joue aucun rôle :

- un même contenu arrivant sous deux noms produit la même empreinte, il
  n'est traité qu'une seule fois ;
- un même nom portant deux contenus différents produit deux empreintes,
  les deux sont traités.

Relancer la pipeline ne crée donc jamais de doublons, ce que vérifient les
tests d'intégration, y compris le scénario de la copie renommée.

## Étape 6 : comportement en cas d'échec

Échec provoqué en déposant dans data/ un fichier corrompu.csv dont la
troisième ligne contient un montant non numérique. Sortie réelle de la
pipeline :

```
ECHEC data\corrompu.csv : ligne 3 : valeur illisible ([<class 'decimal.ConversionSyntax'>])
data\corrompu.csv : echec
data\transactions_1.csv : deja_traite
data\transactions_2.csv : deja_traite
data\transactions_3.csv : deja_traite
1 fichier(s) en echec, code de retour 1
```

Le code de retour vaut 1. La base ne contient aucune trace du fichier en
échec, pas même sa deuxième ligne pourtant valide : le rejet global et la
transaction SQL (commit ou rollback) garantissent l'absence d'insertion
partielle. Le test test_fichier_invalide_code_retour_non_nul_et_base_propre
vérifie ce comportement automatiquement.

### Erreur détectée par mypy mais pas par les tests

Une fonction total_general a été ajoutée temporairement avec une faute de
clé : transaction["montant_centimes"] (le nom de la colonne SQL) au lieu de
transaction["montant"] (la clé du TypedDict). pytest est resté vert
(18 passed à ce stade du projet), car aucun test n'appelle cette fonction.
mypy a répondu :

```
src\traitement.py:125: error: TypedDict "Transaction" has no key "montant_centimes"  [typeddict-item]
Found 1 error in 1 file (checked 9 source files)
```

Ce que cela montre : pytest ne vérifie que le code qu'il exécute, une
fonction jamais appelée peut être fausse sans faire échouer un seul test.
mypy analyse tout le code sans l'exécuter et vérifie la cohérence des types
sur tous les chemins, même ceux qu'aucun test ne couvre. pytest valide le
comportement, mypy valide la cohérence : les deux outils sont
complémentaires.

## Étape 7 : quelles erreurs justifient un retry

Le critère est la cause de l'erreur.

sqlite3.OperationalError signale un problème d'environnement, par exemple
une base momentanément verrouillée par un autre processus. Les données n'y
sont pour rien et la même insertion peut réussir un instant plus tard. Ces
erreurs transitoires justifient un retry.

sqlite3.IntegrityError signale des données qui violent une contrainte de la
base (UNIQUE, clé étrangère). L'erreur est déterministe : rejouer la même
insertion échouera toujours de la même façon. Retenter est inutile et
masquerait un vrai bug. Aucun retry.

Implémentation : inserer_avec_retry (src/persistance.py) retente jusqu'à
3 fois, avec un court délai, uniquement sur OperationalError. Une
IntegrityError remonte immédiatement. Les tests de tests/test_retry.py
simulent les deux familles d'erreurs et vérifient qu'une erreur transitoire
finit par aboutir et qu'une violation de contrainte n'est jamais retentée.

En SQLite local, les occasions de retry légitime restent rares, un seul
processus accédant à la base. La question devient concrète avec un serveur
comme PostgreSQL, où plusieurs clients écrivent en même temps.
