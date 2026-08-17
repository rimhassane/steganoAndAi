# stego_service.py
# -----------------------------------------------------------------------------
# Orchestration de la fonctionnalité "message caché avec redondance" (portée depuis
# le prototype v1.1.1). Ne dépend d'aucun framework web : app.py appelle ces
# fonctions directement depuis ses routes Flask.
# -----------------------------------------------------------------------------

import os

import numpy as np
from PIL import Image

import crypto_layer
import stego_layer

REDONDANCE_PAR_DEFAUT = int(os.environ.get("REDONDANCE_PAR_DEFAUT", "1"))
# seule limite réelle : N est stocké sur 1 octet dans l'en-tête caché (voir stego_layer.py)
N_MAXIMUM_TECHNIQUE = 255
RSA_TAILLE_CLE_BITS = int(os.environ.get("RSA_TAILLE_CLE_BITS", "2048"))
COMPARER_CORRUPTION_POURCENTAGE = float(os.environ.get("COMPARER_CORRUPTION_POURCENTAGE", "5"))
COMPARER_FACTEURS_N = [1, 2, 3]   # facteurs proposés par défaut dans le formulaire de comparaison
NB_MAX_FACTEURS = 8               # borne de sécurité : chaque facteur relance NB_ESSAIS encodages complets
COMPARER_NB_ESSAIS = int(os.environ.get("COMPARER_NB_ESSAIS", "15"))

# correspondance entre le nom de l'algorithme et l'octet de metadata caché dans l'image (voir stego_layer.py)
ALGO_VERS_ID = {"none": 0, "AES": 1, "RSA": 2}
ID_VERS_ALGO = {identifiant: nom for nom, identifiant in ALGO_VERS_ID.items()}


def encode(image: Image.Image, message: str, use_encryption: bool = False, algo: str = "none",
           key: str = "", n: int = 1) -> tuple[Image.Image, dict]:
    message_bytes = message.encode("utf-8")

    if use_encryption:
        donnees_a_cacher, extra = crypto_layer.encrypt_message(message_bytes, algo, key, RSA_TAILLE_CLE_BITS)
        algo_utilise = algo
    else:
        donnees_a_cacher, extra = message_bytes, {}
        algo_utilise = "none"

    metadata = ALGO_VERS_ID[algo_utilise]
    image_resultat = stego_layer.hide_message(image, donnees_a_cacher, n, metadata)
    return image_resultat, extra


def inspecter(image: Image.Image) -> dict:
    metadata, _n, _taille = stego_layer.lire_entete(image)
    algo = ID_VERS_ALGO.get(metadata)
    if algo is None:
        raise ValueError("Métadonnée illisible : cette image ne semble pas provenir de cette fonctionnalité")
    return {"chiffre": algo != "none", "algo": None if algo == "none" else algo}


def decode(image: Image.Image, key: str = "") -> str:
    metadata, donnees_extraites = stego_layer.extract_message(image)
    algo = ID_VERS_ALGO.get(metadata)
    if algo is None:
        raise ValueError("Métadonnée illisible : cette image ne semble pas provenir de cette fonctionnalité")

    if algo == "none":
        message_bytes = donnees_extraites
    else:
        if not key:
            raise ValueError(f"Une clé est nécessaire pour déchiffrer ce message (algorithme détecté : {algo})")
        try:
            message_bytes = crypto_layer.decrypt_message(donnees_extraites, algo, key)
        except Exception:
            raise ValueError("Clé incorrecte : impossible de déchiffrer ce message avec la clé fournie")

    return message_bytes.decode("utf-8", errors="replace")


def corrompre_image(image: Image.Image, pourcentage: float, graine: int = 42,
                     decalage_bits: int = 0, longueur_bits: int | None = None) -> Image.Image:
    tableau = np.array(image.convert("RGB"))
    forme_originale = tableau.shape
    pixels_plats = tableau.flatten().copy()

    longueur = longueur_bits if longueur_bits is not None else (pixels_plats.size - decalage_bits)
    longueur = max(0, min(longueur, pixels_plats.size - decalage_bits))

    generateur = np.random.default_rng(graine)
    nb_valeurs_a_corrompre = int(longueur * pourcentage / 100)
    indices_zone = generateur.choice(longueur, size=nb_valeurs_a_corrompre, replace=False)
    indices_corrompus = indices_zone + decalage_bits
    bits_a_inverser = generateur.integers(0, 8, size=nb_valeurs_a_corrompre)
    masques_xor = (1 << bits_a_inverser).astype(np.uint8)

    pixels_plats[indices_corrompus] = pixels_plats[indices_corrompus] ^ masques_xor

    tableau_corrompu = pixels_plats.reshape(forme_originale)
    return Image.fromarray(tableau_corrompu, mode="RGB")


def pourcentage_octets_corrects(original: bytes, recupere: bytes) -> float:
    if len(original) == 0:
        return 100.0
    longueur_comparaison = min(len(original), len(recupere))
    nb_octets_corrects = sum(1 for i in range(longueur_comparaison) if original[i] == recupere[i])
    return round(100 * nb_octets_corrects / len(original), 2)


def analyser_facteurs(saisie: str) -> list[int]:
    """Transforme la saisie libre de l'utilisateur ("1, 3, 5") en liste de facteurs valides.

    Lève ValueError avec un message directement affichable si la saisie est inexploitable.
    """
    facteurs = []
    for morceau in saisie.replace(";", ",").split(","):   # on tolère le point-virgule comme séparateur
        morceau = morceau.strip()
        if not morceau:
            continue
        if not morceau.isdigit():
            raise ValueError(f"« {morceau} » n'est pas un nombre entier valide.")
        valeur = int(morceau)
        if valeur < 1 or valeur > N_MAXIMUM_TECHNIQUE:
            raise ValueError(f"Le facteur N doit être compris entre 1 et {N_MAXIMUM_TECHNIQUE} (reçu : {valeur}).")
        if valeur not in facteurs:                        # les doublons ne produiraient que des lignes identiques
            facteurs.append(valeur)

    if not facteurs:
        raise ValueError("Indiquez au moins un facteur N à comparer.")
    if len(facteurs) > NB_MAX_FACTEURS:
        raise ValueError(f"{NB_MAX_FACTEURS} facteurs au maximum par comparaison (reçu : {len(facteurs)}).")

    return sorted(facteurs)   # trié : le tableau se lit du moins au plus redondant


def executer_comparaison(image: Image.Image, message: str, pourcentage_corruption: float = None,
                         facteurs: list[int] = None) -> dict:
    pourcentage_corruption = COMPARER_CORRUPTION_POURCENTAGE if pourcentage_corruption is None else pourcentage_corruption
    # les facteurs sont choisis par l'utilisateur ; COMPARER_FACTEURS_N n'est plus qu'une valeur
    # de repli (pré-remplissage du formulaire, appels programmatiques sans argument)
    facteurs = facteurs or COMPARER_FACTEURS_N
    message_bytes = message.encode("utf-8")
    capacite_brute = stego_layer.capacite_brute_octets(image)
    lignes_tableau = []

    for n in facteurs:
        try:
            image_stego = stego_layer.hide_message(image, message_bytes, n)
        except ValueError as erreur:
            lignes_tableau.append({"n": n, "erreur": str(erreur)})
            continue

        capacite_utile = capacite_brute // n
        psnr = stego_layer.calculer_psnr(image, image_stego)
        nb_bits_donnees = len(message_bytes) * n * 8

        robustesses_par_essai = []
        message_recupere_exemple = ""
        for essai in range(COMPARER_NB_ESSAIS):
            image_corrompue = corrompre_image(
                image_stego, pourcentage_corruption, graine=essai,
                decalage_bits=stego_layer.NB_BITS_ENTETE, longueur_bits=nb_bits_donnees,
            )
            try:
                _metadata, message_recupere_bytes = stego_layer.extract_message(image_corrompue)
            except ValueError:
                message_recupere_bytes = b""
            robustesses_par_essai.append(pourcentage_octets_corrects(message_bytes, message_recupere_bytes))
            if essai == 0:
                message_recupere_exemple = message_recupere_bytes.decode("utf-8", errors="replace")

        lignes_tableau.append({
            "n": n,
            "capacite_brute_octets": capacite_brute,
            "capacite_utile_octets": capacite_utile,
            "psnr_db": round(psnr, 2) if psnr != float("inf") else None,
            "corruption_testee_pourcentage": pourcentage_corruption,
            "message_recupere_apres_corruption": message_recupere_exemple,
            "robustesse_pourcentage": round(sum(robustesses_par_essai) / len(robustesses_par_essai), 2),
        })

    conclusion = (
        "Plus on augmente la redondance (N), plus le message caché résiste aux altérations de "
        "l'image, mais moins on peut cacher de données utiles : c'est un compromis capacité/robustesse."
    )
    return {"resultats": lignes_tableau, "conclusion": conclusion}
