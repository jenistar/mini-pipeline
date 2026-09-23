"""Test d'intégration de la pipeline complète (étape 5).
"""

import sqlite3
from pathlib import Path

from src.persistance import creer_connexion
from src.pipeline import lancer_pipeline


def compter(connexion: sqlite3.Connection, requete: str) -> int:
    """Petit utilitaire : exécute une requête et retourne le premier entier."""
    resultat = connexion.execute(requete).fetchone()[0]
    return int(resultat)


def test_pipeline_insere_les_bonnes_valeurs(tmp_path: Path) -> None:
    dossier = tmp_path / "data"
    base = tmp_path / "pipeline.db"

    code_retour = lancer_pipeline(dossier, base)
    assert code_retour == 0

    connexion = creer_connexion(base)
    try:
        # Nombre de lignes insérées (graine 42 : 10 + 6 + 7 transactions)
        assert compter(connexion, "SELECT COUNT(*) FROM fichiers") == 3
        assert compter(connexion, "SELECT COUNT(*) FROM transactions") == 23

        # Totaux par iban d'origine, consolidés sur les 3 fichiers
        total_bnp = connexion.execute(
            "SELECT SUM(total_centimes) FROM totaux_iban_origine WHERE iban = ?",
            ("FR7630006000011234567890189",),
        ).fetchone()[0]
        assert total_bnp == 1925481

        total_unicredit = connexion.execute(
            "SELECT SUM(total_centimes) FROM totaux_iban_origine WHERE iban = ?",
            ("IT60X0542811101000000123456",),
        ).fetchone()[0]
        assert total_unicredit == 597152

        # Cohérence globale : la somme des totaux doit retomber exactement
        # sur la somme des montants des transactions (envoyé = reçu)
        somme_montants = compter(
            connexion, "SELECT SUM(montant_centimes) FROM transactions"
        )
        assert somme_montants == 6687577
        assert (
            compter(connexion, "SELECT SUM(total_centimes) FROM totaux_iban_origine")
            == somme_montants
        )
        assert (
            compter(
                connexion, "SELECT SUM(total_centimes) FROM totaux_iban_destinataire"
            )
            == somme_montants
        )

        # Nombre de transactions marquées au-dessus de 5000
        assert (
            compter(
                connexion, "SELECT COUNT(*) FROM transactions WHERE gros_montant = 1"
            )
            == 2
        )
    finally:
        connexion.close()


def test_relancer_la_pipeline_ne_cree_pas_de_doublons(tmp_path: Path) -> None:
    dossier = tmp_path / "data"
    base = tmp_path / "pipeline.db"

    assert lancer_pipeline(dossier, base) == 0
    # Second lancement : les fichiers sont regénérés à l'identique (graine
    # fixe), leurs empreintes sont déjà en base, rien ne doit être réinséré.
    assert lancer_pipeline(dossier, base) == 0

    connexion = creer_connexion(base)
    try:
        assert compter(connexion, "SELECT COUNT(*) FROM fichiers") == 3
        assert compter(connexion, "SELECT COUNT(*) FROM transactions") == 23
        assert compter(connexion, "SELECT COUNT(*) FROM totaux_iban_origine") > 0
    finally:
        connexion.close()


def test_meme_contenu_sous_un_autre_nom_est_ignore(tmp_path: Path) -> None:
    dossier = tmp_path / "data"
    base = tmp_path / "pipeline.db"

    assert lancer_pipeline(dossier, base) == 0
    # On copie un fichier déjà traité sous un autre nom : même contenu,
    # même empreinte, il doit être reconnu et ignoré.
    copie = dossier / "copie_sous_un_autre_nom.csv"
    copie.write_bytes((dossier / "transactions_1.csv").read_bytes())
    assert lancer_pipeline(dossier, base) == 0

    connexion = creer_connexion(base)
    try:
        assert compter(connexion, "SELECT COUNT(*) FROM fichiers") == 3
        assert compter(connexion, "SELECT COUNT(*) FROM transactions") == 23
    finally:
        connexion.close()


def test_fichier_invalide_code_retour_non_nul_et_base_propre(tmp_path: Path) -> None:
    """Étape 6 : un fichier corrompu fait échouer la pipeline proprement.
"""
    dossier = tmp_path / "data"
    base = tmp_path / "pipeline.db"
    dossier.mkdir()
    contenu_corrompu = (
        "datetime_transaction,iban_origine,pays_source,banque_source,"
        "iban_destinataire,pays_destinataire,montant,devise\n"
        "2024-03-01T09:12:00,FR001,FR,BANQUE_A,DE001,DE,100.00,EUR\n"
        "2024-03-01T10:00:00,FR001,FR,BANQUE_A,DE001,DE,pas_un_nombre,EUR\n"
    )
    (dossier / "zz_corrompu.csv").write_text(contenu_corrompu, encoding="utf-8")

    code_retour = lancer_pipeline(dossier, base)
    assert code_retour == 1

    connexion = creer_connexion(base)
    try:
        # Les 3 fichiers générés valides sont passés
        assert compter(connexion, "SELECT COUNT(*) FROM fichiers") == 3
        assert compter(connexion, "SELECT COUNT(*) FROM transactions") == 23
        # Le fichier corrompu n'a laissé aucune trace
        noms = [ligne[0] for ligne in connexion.execute("SELECT nom FROM fichiers")]
        assert "zz_corrompu.csv" not in noms
    finally:
        connexion.close()