"""Étape 4 : assemblage de la pipeline complète.
"""

import hashlib
import sqlite3
from pathlib import Path
from typing import Literal
from src.generation import generer_fichiers
from src.persistance import creer_connexion, creer_tables, inserer_avec_retry
from src.traitement import LigneInvalideError, charger_fichier
CHEMIN_BASE: Path = Path("pipeline.db")
DOSSIER_DONNEES: Path = Path("data")

StatutFichier = Literal["insere", "deja_traite", "echec"]


def calculer_empreinte(chemin: Path) -> str:
    """Empreinte SHA-256 du contenu du fichier.

    Identifie le contenu indépendamment du nom : même contenu sous deux
    noms = même empreinte, même nom avec deux contenus = deux empreintes.
    """
    return hashlib.sha256(chemin.read_bytes()).hexdigest()


def fichier_deja_traite(connexion: sqlite3.Connection, empreinte: str) -> bool:
    """Vrai si un fichier avec cette empreinte est déjà en base."""
    ligne = connexion.execute(
        "SELECT 1 FROM fichiers WHERE empreinte = ?", (empreinte,)
    ).fetchone()
    return ligne is not None


def traiter_fichier(connexion: sqlite3.Connection, chemin: Path) -> StatutFichier:
    """Traite un fichier de bout en bout et retourne son statut."""
    empreinte = calculer_empreinte(chemin)
    if fichier_deja_traite(connexion, empreinte):
        return "deja_traite"
    try:
        transactions = charger_fichier(chemin)
        inserer_avec_retry(connexion, chemin.name, empreinte, transactions)
    except (LigneInvalideError, OSError, sqlite3.Error) as erreur:
        print(f"ECHEC {chemin} : {erreur}")
        return "echec"
    return "insere"


def lancer_pipeline(
    dossier: Path = DOSSIER_DONNEES, chemin_base: Path = CHEMIN_BASE
) -> int:
    """Exécute la pipeline complète et retourne le code de sortie."""
    generer_fichiers(dossier)
    fichiers = sorted(dossier.glob("*.csv"))
    connexion = creer_connexion(chemin_base)
    nb_echecs = 0
    try:
        creer_tables(connexion)
        for chemin in fichiers:
            statut = traiter_fichier(connexion, chemin)
            print(f"{chemin} : {statut}")
            if statut == "echec":
                nb_echecs += 1
    finally:
        connexion.close()
    if nb_echecs > 0:
        print(f"{nb_echecs} fichier(s) en echec, code de retour 1")
        return 1
    return 0