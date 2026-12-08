#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ajouter_sous_titres.py
======================
Ajoute une piste de sous-titres à un brouillon CapCut (draft_content.json)
à partir d'une transcription Whisper qui contient les minutages MOT PAR MOT
du rush brut (avant montage).

Principe :
  1. On lit les mots de Whisper (temps exprimés dans le rush brut).
  2. On lit les plans de la piste vidéo principale du montage : chaque plan dit
     « tel morceau du rush (source_timerange) est placé à tel endroit de la
     timeline (target_timerange) ».
  3. Chaque mot est recalé du temps « rush » vers le temps « timeline ».
     Les mots tombés dans une partie coupée (silence, prise ratée) sont écartés.
  4. Les mots restants sont regroupés en lignes de 5 mots maximum, en coupant
     de préférence aux ponctuations et aux pauses, sans laisser de mot orphelin.
  5. Chaque ligne devient un texte CapCut (type « subtitle ») sur une nouvelle
     piste texte, avec une petite animation d'apparition « pop » réalisée par
     images clés d'échelle (aucune ressource externe à télécharger).

Usage :
  python3 ajouter_sous_titres.py draft_content.json transcription.json sortie.json
          [--mots-max 5] [--srt apercu.srt]

Formats de transcription acceptés :
  - openai-whisper / faster-whisper / whisperX : {"segments": [{"words": [{"word", "start", "end"}]}]}
  - liste simple : [{"word"|"text", "start", "end"}]  ou  {"words": [...]}
  - whisper.cpp JSON complet (-ojf) : {"transcription": [{"tokens": [{"text", "offsets": {"from","to"}}]}]}
"""

import argparse
import copy
import json
import math
import re
import sys
import uuid

US = 1_000_000                      # CapCut compte le temps en microsecondes
NOM_PISTE = "Sous-titres auto"      # nom de la piste créée (sert aussi à la remplacer si on relance)

# --- Réglages visuels (modifiables ensuite dans CapCut) ---------------------
TAILLE_POLICE = 8.0                 # taille du texte (échelle CapCut)
POSITION_Y = -0.75                  # -1 = bord bas, 0 = centre, 1 = bord haut
LARGEUR_MAX_LIGNE = 0.82            # largeur max d'une ligne (fraction de l'écran)
EPAISSEUR_CONTOUR = 0.08            # contour noir autour du texte blanc

# --- Réglages de l'animation d'apparition (pop) -----------------------------
# Liste de (instant en µs depuis le début du sous-titre, échelle).
# 0.6 → 1.06 → 1.0 : le texte « surgit » légèrement puis se pose, en ~0,17 s.
ANIMATION_POP = [(0, 0.6), (100_000, 1.06), (166_666, 1.0)]

# --- Réglages du découpage ---------------------------------------------------
PAUSE_COUPURE = 0.5 * US            # une pause plus longue force un changement de ligne
MAINTIEN_FIN = 0.20 * US            # le sous-titre reste affiché un peu après le dernier mot
TROU_A_COMBLER = 0.30 * US          # si l'écart avec la ligne suivante est plus court, on l'enchaîne
DUREE_MIN = 0.40 * US               # durée minimale d'affichage d'une ligne (si la place le permet)

# Mots sur lesquels on évite de terminer une ligne (articles, prépositions…),
# pour ne pas couper « le / capital » ou « de / l'argent ».
MOTS_OUTILS = {
    "le", "la", "les", "l'", "un", "une", "des", "du", "de", "d'", "au", "aux",
    "à", "en", "et", "ou", "mais", "que", "qu'", "qui", "ce", "cette", "ces",
    "mon", "ma", "mes", "ton", "ta", "tes", "son", "sa", "ses", "notre", "nos",
    "votre", "vos", "leur", "leurs", "je", "tu", "il", "elle", "on", "nous",
    "vous", "ils", "elles", "j'", "c'", "s'", "n'", "m'", "t'", "ne", "pour",
    "par", "sur", "dans", "avec", "sans", "chez", "très", "plus", "pas",
}


def nouvel_id():
    """Identifiant au format de CapCut (UUID en majuscules)."""
    return str(uuid.uuid4()).upper()


# =============================================================================
# 1. Lecture de la transcription
# =============================================================================
def charger_mots(chemin):
    """Retourne une liste de dicts {texte, debut, fin} (temps en µs dans le rush)."""
    with open(chemin, encoding="utf-8") as f:
        data = json.load(f)

    bruts = []  # liste de (texte, debut_s, fin_s) ; debut/fin peuvent être None

    if isinstance(data, dict) and "segments" in data:
        # Format openai-whisper / faster-whisper / whisperX
        for seg in data["segments"]:
            for w in seg.get("words") or []:
                bruts.append((w.get("word", w.get("text", "")), w.get("start"), w.get("end")))
    elif isinstance(data, dict) and "transcription" in data:
        # Format whisper.cpp : les « tokens » sont des morceaux de mots ;
        # un token qui commence par une espace démarre un nouveau mot.
        for seg in data["transcription"]:
            for tok in seg.get("tokens", []):
                t = tok.get("text", "")
                if t.startswith("[_") or not t.strip():
                    continue  # jetons techniques ([_BEG_], [_TT_…])
                deb = tok["offsets"]["from"] / 1000.0
                fin = tok["offsets"]["to"] / 1000.0
                if t.startswith(" ") or not bruts:
                    bruts.append((t, deb, fin))
                else:
                    # suite du mot précédent : on colle le texte et on prolonge la fin
                    tx, d0, _ = bruts[-1]
                    bruts[-1] = (tx + t, d0, fin)
    else:
        liste = data.get("words", []) if isinstance(data, dict) else data
        for w in liste:
            bruts.append((w.get("word", w.get("text", "")), w.get("start"), w.get("end")))

    # whisperX peut omettre les temps de certains mots (chiffres…) :
    # on les déduit des mots voisins.
    mots = []
    for i, (texte, deb, fin) in enumerate(bruts):
        texte = texte.strip()
        if not texte:
            continue
        if deb is None:
            deb = mots[-1]["fin"] / US if mots else 0.0
        if fin is None:
            suivant = next((b[1] for b in bruts[i + 1:] if b[1] is not None), None)
            fin = suivant if suivant is not None else deb + 0.3
        mots.append({"texte": texte, "debut": int(round(deb * US)), "fin": int(round(max(fin, deb) * US))})
    return mots


# =============================================================================
# 2. Lecture des plans du montage
# =============================================================================
def plans_du_montage(draft):
    """Retourne les plans de la piste vidéo principale, triés dans l'ordre du rush.

    Chaque plan : {src_debut, src_fin, cible_debut, vitesse}.
    On repère le rush comme le média le plus utilisé de la piste vidéo la plus fournie.
    """
    videos = {m["id"]: m for m in draft["materials"].get("videos", [])}
    pistes_video = [t for t in draft["tracks"] if t["type"] == "video"]
    piste = max(pistes_video, key=lambda t: len(t["segments"]))

    # média principal = chemin le plus fréquent sur cette piste
    compte = {}
    for s in piste["segments"]:
        chemin = videos.get(s["material_id"], {}).get("path")
        compte[chemin] = compte.get(chemin, 0) + 1
    rush = max(compte, key=compte.get)

    plans = []
    for s in piste["segments"]:
        if videos.get(s["material_id"], {}).get("path") != rush or not s.get("source_timerange"):
            continue
        src, cib = s["source_timerange"], s["target_timerange"]
        plans.append({
            "src_debut": src["start"],
            "src_fin": src["start"] + src["duration"],
            "cible_debut": cib["start"],
            "cible_fin": cib["start"] + cib["duration"],
            "vitesse": s.get("speed", 1.0) or 1.0,
        })
    plans.sort(key=lambda p: p["src_debut"])
    return plans, rush


def vers_timeline(t, plan):
    """Convertit un instant du rush (µs) en instant de la timeline, dans un plan donné."""
    t = min(max(t, plan["src_debut"]), plan["src_fin"])
    return plan["cible_debut"] + (t - plan["src_debut"]) / plan["vitesse"]


def recaler_mots(mots, plans):
    """Ajoute à chaque mot ses temps dans la timeline, ou le marque comme coupé.

    Un mot est conservé si son début tombe dans un plan gardé, ou si au moins
    la moitié de sa durée est conservée. (Whisper étire parfois la fin d'un mot
    dans le silence qui suit : on se fie donc surtout au début.)
    """
    for m in mots:
        d, f = m["debut"], max(m["fin"], m["debut"] + 1)
        touches = [p for p in plans if p["src_debut"] < f and p["src_fin"] > d]
        garde = sum(min(f, p["src_fin"]) - max(d, p["src_debut"]) for p in touches)
        debut_garde = any(p["src_debut"] <= d + 30_000 < p["src_fin"] for p in plans)
        if touches and (debut_garde or garde >= 0.5 * (f - d)):
            m["t_debut"] = vers_timeline(max(d, touches[0]["src_debut"]), touches[0])
            m["t_fin"] = vers_timeline(min(f, touches[-1]["src_fin"]), touches[-1])
            m["coupe"] = False
        else:
            m["coupe"] = True
    return mots


# =============================================================================
# 3. Découpage en lignes
# =============================================================================
def nettoie(mot):
    """Forme simplifiée d'un mot pour les comparaisons (minuscules, sans ponctuation)."""
    return re.sub(r"[^\w']", "", mot.lower())


def fin_de_phrase(mot):
    return bool(re.search(r"[.?!…:]$", mot))


def blocs_insecables(mots):
    """Découpe la suite des mots conservés en blocs entre deux coupures « fortes » :
    fin de phrase, pause, ou mots supprimés au montage entre deux mots gardés."""
    blocs, courant, mot_coupe_entre = [], [], False
    for m in mots:
        if m["coupe"]:
            mot_coupe_entre = True
            continue
        if courant:
            precedent = courant[-1]
            pause = m["t_debut"] - precedent["t_fin"]
            if fin_de_phrase(precedent["texte"]) or pause > PAUSE_COUPURE or mot_coupe_entre:
                blocs.append(courant)
                courant = []
        courant.append(m)
        mot_coupe_entre = False
    if courant:
        blocs.append(courant)
    return blocs


def decouper_bloc(bloc, mots_max):
    """Répartit un bloc en lignes de `mots_max` mots au plus, de façon équilibrée.

    Programmation dynamique : on minimise le nombre de lignes, puis on évite
    les lignes d'un seul mot, les fins de ligne sur un mot-outil (« de », « le »…),
    et on favorise les coupures après une virgule.
    """
    n = len(bloc)
    meilleur = [math.inf] * (n + 1)   # meilleur[i] = coût minimal pour placer les i premiers mots
    retour = [0] * (n + 1)
    meilleur[0] = 0
    for i in range(1, n + 1):
        for j in range(max(0, i - mots_max), i):
            taille = i - j
            cout = 100                                    # chaque ligne coûte : on en veut peu
            cout += {1: 30, 2: 6}.get(taille, 0)           # pénalise les lignes trop courtes
            if i < n:                                      # coût de la coupure après le mot i-1
                dernier = bloc[i - 1]["texte"]
                if dernier.endswith((",", ";")):
                    cout -= 8
                if nettoie(dernier) in MOTS_OUTILS:
                    cout += 12
            if meilleur[j] + cout < meilleur[i]:
                meilleur[i], retour[i] = meilleur[j] + cout, j
    # reconstruction des lignes à partir des points de coupure retenus
    lignes, i = [], n
    while i > 0:
        lignes.append(bloc[retour[i]:i])
        i = retour[i]
    return lignes[::-1]


def texte_de_ligne(mots):
    """Assemble le texte d'une ligne ; retire la virgule ou le point final (garde ? et !)."""
    texte = " ".join(m["texte"] for m in mots)
    texte = re.sub(r"\s+", " ", texte).strip()
    return re.sub(r"[,;.]+$", "", texte).strip()


# =============================================================================
# 4. Minutage des lignes (calé sur les images de la timeline)
# =============================================================================
def minuter(lignes, fps, duree_totale):
    """Calcule début/fin de chaque ligne en numéros d'image, sans chevauchement."""
    def img(t):  # µs → numéro d'image le plus proche
        return int(round(t * fps / US))

    brut = []
    for mots in lignes:
        brut.append([mots[0]["t_debut"], mots[-1]["t_fin"] + MAINTIEN_FIN, texte_de_ligne(mots)])

    for k, ligne in enumerate(brut):
        suivant = brut[k + 1][0] if k + 1 < len(brut) else duree_totale
        if ligne[1] < ligne[0] + DUREE_MIN:
            ligne[1] = ligne[0] + DUREE_MIN               # durée minimale lisible
        if suivant - ligne[1] < TROU_A_COMBLER:
            ligne[1] = suivant                            # enchaîne sans clignotement
        ligne[1] = min(ligne[1], suivant, duree_totale)   # jamais de chevauchement

    resultat, fin_prec = [], 0
    derniere_image = img(duree_totale)
    for deb, fin, texte in brut:
        i0 = max(img(deb), fin_prec)
        i1 = min(max(img(fin), i0 + 1), derniere_image)
        if i1 <= i0 or not texte:
            continue
        resultat.append((i0, i1, texte))
        fin_prec = i1
    return resultat


def us_image(i, fps):
    """Numéro d'image → µs, arrondi comme CapCut (troncature)."""
    return int(i * US // fps)


# =============================================================================
# 5. Construction des objets CapCut
# =============================================================================
def longueur_utf16(texte):
    """CapCut mesure les plages de style en unités UTF-16 (compte les emojis double)."""
    return len(texte.encode("utf-16-le")) // 2


def materiau_texte(texte):
    """Matériau « texte » CapCut : texte blanc, gras, contour noir, centré."""
    contenu = {
        "styles": [{
            "fill": {"alpha": 1.0, "content": {"render_type": "solid",
                                               "solid": {"alpha": 1.0, "color": [1.0, 1.0, 1.0]}}},
            "range": [0, longueur_utf16(texte)],
            "size": TAILLE_POLICE,
            "bold": True,
            "italic": False,
            "underline": False,
            "strokes": [{"content": {"solid": {"alpha": 1.0, "color": [0.0, 0.0, 0.0]}},
                         "width": EPAISSEUR_CONTOUR}],
        }],
        "text": texte,
    }
    return {
        "id": nouvel_id(),
        "type": "subtitle",                 # se comporte comme un sous-titre (retour à la ligne auto)
        "content": json.dumps(contenu, ensure_ascii=False),
        "add_type": 0,
        "alignment": 1,                     # centré
        "typesetting": 0,                   # horizontal
        "letter_spacing": 0.0,
        "line_spacing": 0.02,
        "line_feed": 1,
        "line_max_width": LARGEUR_MAX_LIGNE,
        "force_apply_line_max_width": False,
        "check_flag": 15,                   # 7 = texte de base, +8 = contour actif
        "global_alpha": 1.0,
        "text_alpha": 1.0,
        "text_color": "#FFFFFF",
        "text_size": 30,
        "font_size": TAILLE_POLICE,
        "border_alpha": 1.0,
        "border_color": "#000000",
        "border_width": EPAISSEUR_CONTOUR,
        "bold_width": 0.0,
        "italic_degree": 0,
        "underline": False,
        "underline_offset": 0.22,
        "underline_width": 0.05,
        "has_shadow": False,
        "shadow_alpha": 0.9,
        "shadow_angle": -45.0,
        "shadow_color": "",
        "shadow_distance": 5.0,
        "shadow_point": {"x": 0.6363961030678928, "y": -0.6363961030678928},
        "shadow_smoothing": 0.45,
        "background_alpha": 1.0,
        "background_color": "",
        "background_height": 0.14,
        "background_horizontal_offset": 0.0,
        "background_round_radius": 0.0,
        "background_style": 0,
        "background_vertical_offset": 0.0,
        "background_width": 0.14,
        "fixed_height": -1.0,
        "fixed_width": -1.0,
        "inner_padding": -1.0,
        "initial_scale": 1.0,
        "is_rich_text": False,
        "layer_weight": 1,
        "font_id": "", "font_name": "", "font_path": "", "font_resource_id": "",
        "font_title": "none", "font_url": "", "font_category_id": "", "font_category_name": "",
        "font_source_platform": 0, "font_team_id": "", "fonts": [],
        "group_id": "", "name": "", "language": "", "ktv_color": "",
        "multi_language_current": "none",
        "original_size": [],
        "preset_category": "", "preset_category_id": "", "preset_has_set_alignment": False,
        "preset_id": "", "preset_index": 0, "preset_name": "",
        "recognize_task_id": "", "recognize_type": 0, "relevance_segment": [],
        "shape_clip_x": False, "shape_clip_y": False,
        "source_from": "", "style_name": "", "sub_type": 0,
        "subtitle_keywords": None, "subtitle_template_original_fontsize": 0.0,
        "text_curve": None, "text_preset_resource_id": "", "text_to_audio_ids": [],
        "tts_auto_update": False, "use_effect_default_color": True,
        "words": {"end_time": [], "start_time": [], "text": []},
    }


def images_cles_pop(duree):
    """Images clés d'échelle X et Y (même format que celles déjà présentes dans le projet).

    Si le sous-titre est très court, l'animation est comprimée pour tenir dans
    le premier tiers de sa durée.
    """
    facteur = min(1.0, (duree / 3) / ANIMATION_POP[-1][0])
    pistes = []
    for propriete in ("KFTypeScaleX", "KFTypeScaleY"):
        pistes.append({
            "id": nouvel_id(),
            "material_id": "",
            "property_type": propriete,
            "keyframe_list": [{
                "id": nouvel_id(),
                "curveType": "Line",
                "time_offset": int(instant * facteur),
                "left_control": {"x": 0.0, "y": 0.0},
                "right_control": {"x": 0.0, "y": 0.0},
                "values": [valeur],
                "string_value": "",
                "graphID": "",
            } for instant, valeur in ANIMATION_POP],
        })
    return pistes


def segment_texte(modele, materiau, debut_us, duree_us, index_piste):
    """Segment de timeline pour un texte, construit à partir d'un segment existant du
    projet (pour hériter exactement des champs attendus par cette version de CapCut)."""
    seg = copy.deepcopy(modele)
    seg.update({
        "id": nouvel_id(),
        "material_id": materiau["id"],
        "source_timerange": None,           # un texte n'a pas de source
        "target_timerange": {"start": debut_us, "duration": duree_us},
        "render_timerange": {"start": 0, "duration": 0},
        "extra_material_refs": [],
        "common_keyframes": images_cles_pop(duree_us),
        "keyframe_refs": [],
        "clip": {
            "alpha": 1.0,
            "flip": {"horizontal": False, "vertical": False},
            "rotation": 0.0,
            "rotation3d": [],
            "scale": {"x": 1.0, "y": 1.0},
            "transform": {"x": 0.0, "y": POSITION_Y},
        },
        "uniform_scale": {"on": True, "value": 1.0},
        "speed": 1.0,
        "volume": 1.0,
        "last_nonzero_volume": 1.0,
        "reverse": False,
        "visible": True,
        "render_index": 14000,              # au-dessus de la vidéo
        "track_render_index": index_piste,
        "hdr_settings": None,
        "caption_info": None,
        "group_id": "",
        "raw_segment_id": "",
        "template_id": "",
    })
    return seg


# =============================================================================
# 6. Programme principal
# =============================================================================
def ajouter_sous_titres(draft, mots, mots_max=5):
    fps = draft.get("fps", 30.0) or 30.0
    plans, rush = plans_du_montage(draft)
    recaler_mots(mots, plans)

    lignes = []
    for bloc in blocs_insecables(mots):
        lignes.extend(decouper_bloc(bloc, mots_max))
    minutage = minuter(lignes, fps, draft["duration"])

    # Si une piste de sous-titres auto existe déjà (relance du script), on la remplace.
    anciens = set()
    for t in draft["tracks"]:
        if t["type"] == "text" and t.get("name") == NOM_PISTE:
            anciens |= {s["material_id"] for s in t["segments"]}
    draft["tracks"] = [t for t in draft["tracks"] if not (t["type"] == "text" and t.get("name") == NOM_PISTE)]
    draft["materials"]["texts"] = [m for m in draft["materials"].get("texts", []) if m["id"] not in anciens]

    modele = next(t for t in draft["tracks"] if t["type"] == "video")["segments"][0]
    index_piste = len(draft["tracks"])
    segments = []
    for i0, i1, texte in minutage:
        mat = materiau_texte(texte)
        draft["materials"]["texts"].append(mat)
        deb = us_image(i0, fps)
        segments.append(segment_texte(modele, mat, deb, us_image(i1, fps) - deb, index_piste))

    draft["tracks"].append({
        "id": nouvel_id(),
        "type": "text",
        "flag": 0,
        "attribute": 0,
        "name": NOM_PISTE,
        "is_default_name": False,
        "segments": segments,
    })

    stats = {
        "rush": rush,
        "plans": len(plans),
        "mots": len(mots),
        "mots_coupes": sum(1 for m in mots if m["coupe"]),
        "sous_titres": len(segments),
    }
    return draft, minutage, stats


def ecrire_srt(minutage, fps, chemin):
    """Aperçu lisible des sous-titres, en temps de la timeline montée."""
    def tc(i):
        ms = int(round(i * 1000 / fps))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    with open(chemin, "w", encoding="utf-8") as f:
        for n, (i0, i1, texte) in enumerate(minutage, 1):
            f.write(f"{n}\n{tc(i0)} --> {tc(i1)}\n{texte}\n\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("draft")
    ap.add_argument("transcription")
    ap.add_argument("sortie")
    ap.add_argument("--mots-max", type=int, default=5)
    ap.add_argument("--srt", help="écrit aussi un aperçu .srt calé sur le montage")
    args = ap.parse_args()

    with open(args.draft, encoding="utf-8") as f:
        draft = json.load(f)
    mots = charger_mots(args.transcription)
    draft, minutage, stats = ajouter_sous_titres(draft, mots, args.mots_max)

    # CapCut écrit son JSON compact, sans échappement des accents : on fait pareil.
    with open(args.sortie, "w", encoding="utf-8") as f:
        json.dump(draft, f, ensure_ascii=False, separators=(",", ":"))
    if args.srt:
        ecrire_srt(minutage, draft.get("fps", 30.0), args.srt)
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.exit(main())
