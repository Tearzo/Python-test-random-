"""Générateur de super techniques — façon Inazuma Eleven (pygame)

Installation : pip install pygame
Lancement    : python generateur_super_technique.py
Commandes    : Espace / clic = nouvelle technique, Échap = quitter

CE QUE TU VAS APPRENDRE EN LISANT CE CODE
-----------------------------------------
- les listes et les dictionnaires (les "ingrédients" des techniques)
- le hasard avec random.choice / random.randint
- un peu de grammaire en code : accorder un adjectif avec un nom
- une petite animation (jauge de puissance qui se remplit, particules)

PRINCIPE
--------
Une technique = NOM + ADJECTIF D'ÉLÉMENT, par exemple « Dragon Foudroyant ».
On tire au hasard : une catégorie, un nom, un élément, une puissance.
La puissance donne un rang (C, B, A, S, SS).
"""
import math
import random
import sys

import pygame

W, H = 800, 520
FPS = 60

# ---------------------------------------------------------------------------
# LES INGRÉDIENTS (modifie-les pour inventer ton propre univers !)
# ---------------------------------------------------------------------------
# Chaque nom est associé à son genre : "m" (masculin) ou "f" (féminin).
# On en a besoin pour accorder l'adjectif : « Dragon Ardent » / « Tornade Ardente ».
NOMS = [
    ("Tornade", "f"), ("Dragon", "m"), ("Tir", "m"), ("Météore", "m"),
    ("Griffe", "f"), ("Lame", "f"), ("Marteau", "m"), ("Phénix", "m"),
    ("Comète", "f"), ("Vague", "f"), ("Spirale", "f"), ("Faucon", "m"),
]

# Un dictionnaire : clé = nom de l'élément, valeur = ses caractéristiques.
#   "adj"   : (adjectif masculin, adjectif féminin)
#   "color" : couleur RVB utilisée pour les effets
ELEMENTS = {
    "Feu":    {"adj": ("Ardent", "Ardente"),                         "color": (255, 120, 30)},
    "Vent":   {"adj": ("Tourbillonnant", "Tourbillonnante"),         "color": (120, 230, 220)},
    "Foudre": {"adj": ("Foudroyant", "Foudroyante"),                 "color": (255, 225, 60)},
    "Glace":  {"adj": ("Glacial", "Glaciale"),                       "color": (150, 200, 255)},
    "Terre":  {"adj": ("Titanesque", "Titanesque"),                  "color": (150, 200, 90)},
}

CATEGORIES = ["Tir", "Dribble", "Blocage", "Arrêt de gardien"]

# (puissance minimale, rang) — on parcourt de la plus haute à la plus basse.
RANGS = [(90, "SS"), (75, "S"), (55, "A"), (35, "B"), (0, "C")]


def generer():
    """Tire au hasard une technique et renvoie un dictionnaire."""
    nom, genre = random.choice(NOMS)
    element = random.choice(list(ELEMENTS))         # on choisit parmi les clés
    adj_m, adj_f = ELEMENTS[element]["adj"]
    adjectif = adj_m if genre == "m" else adj_f     # accord en genre
    puissance = random.randint(10, 100)
    rang = next(r for seuil, r in RANGS if puissance >= seuil)
    return {
        "nom": f"{nom} {adjectif}",
        "element": element,
        "couleur": ELEMENTS[element]["color"],
        "categorie": random.choice(CATEGORIES),
        "puissance": puissance,
        "rang": rang,
    }


# ---------------------------------------------------------------------------
# AFFICHAGE
# ---------------------------------------------------------------------------
def texte(surface, font, msg, color, center=None, midleft=None, max_w=None):
    """Affiche un texte (et le rétrécit s'il dépasse `max_w`)."""
    img = font.render(msg, True, color)
    if max_w and img.get_width() > max_w:
        k = max_w / img.get_width()
        img = pygame.transform.smoothscale(img, (int(img.get_width() * k), int(img.get_height() * k)))
    rect = img.get_rect()
    if center:
        rect.center = center
    if midleft:
        rect.midleft = midleft
    surface.blit(img, rect)


def main():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Générateur de super techniques")
    clock = pygame.time.Clock()

    f_big = pygame.font.SysFont("impact,arialblack,arial", 64, italic=True)
    f_mid = pygame.font.SysFont("arial", 26, bold=True)
    f_small = pygame.font.SysFont("arial", 18)
    f_rank = pygame.font.SysFont("impact,arialblack,arial", 70)

    tech = generer()
    age = 0.0                 # secondes écoulées depuis la dernière génération
    parts = []                # particules : [x, y, vx, vy, vie]
    ring = 0.0                # rayon de l'onde de choc

    def explosion():
        """Lance l'effet visuel de la technique qui vient d'être tirée."""
        nonlocal age, ring
        age, ring = 0.0, 20.0
        parts.clear()
        for _ in range(120):
            a, s = random.random() * math.tau, 1 + random.random() * 8
            parts.append([W / 2, H * 0.38, math.cos(a) * s, math.sin(a) * s, 1.0])

    explosion()

    while True:
        dt = clock.tick(FPS) / 1000
        age += dt
        for e in pygame.event.get():
            if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                pygame.quit()
                sys.exit()
            if e.type == pygame.MOUSEBUTTONDOWN or (e.type == pygame.KEYDOWN and e.key == pygame.K_SPACE):
                tech = generer()
                explosion()
                print(f"{tech['nom']} — {tech['element']} — {tech['categorie']} — "
                      f"puissance {tech['puissance']} (rang {tech['rang']})")

        col = tech["couleur"]
        screen.fill((10, 12, 28))

        # Onde de choc : un cercle qui grandit et s'estompe.
        if ring < 700:
            ring += 14
            fade = max(0.0, 1 - ring / 700)
            c = tuple(int(v * fade) for v in col)
            pygame.draw.circle(screen, c, (W // 2, int(H * 0.38)), int(ring), 4)

        # Particules : même physique que dans l'animation de l'éclair.
        for p in parts:
            p[0] += p[2]; p[1] += p[3]; p[3] += 0.12; p[4] -= 0.015
            c = tuple(int(v * max(p[4], 0)) for v in col)
            pygame.draw.rect(screen, c, (p[0], p[1], 4, 4))
        parts[:] = [p for p in parts if p[4] > 0]

        # Nom de la technique (avec une ombre colorée).
        texte(screen, f_big, tech["nom"].upper(), tuple(v // 3 for v in col),
              center=(W // 2 + 4, int(H * 0.38) + 4), max_w=W - 60)
        texte(screen, f_big, tech["nom"].upper(), (255, 255, 255),
              center=(W // 2, int(H * 0.38)), max_w=W - 60)

        # Informations : élément et catégorie.
        texte(screen, f_mid, f"Élément : {tech['element']}", col, center=(W // 2, int(H * 0.38) + 60))
        texte(screen, f_small, f"Catégorie : {tech['categorie']}", (200, 200, 220),
              center=(W // 2, int(H * 0.38) + 92))

        # Jauge de puissance : elle se remplit en 1 seconde (min(age, 1)).
        bx, by, bw, bh = 120, int(H * 0.72), W - 240, 26
        pygame.draw.rect(screen, (35, 38, 60), (bx, by, bw, bh), border_radius=8)
        rempli = bw * (tech["puissance"] / 100) * min(age, 1.0)
        pygame.draw.rect(screen, col, (bx, by, rempli, bh), border_radius=8)
        texte(screen, f_small, "PUISSANCE", (200, 200, 220), midleft=(bx, by - 14))
        texte(screen, f_mid, str(int(tech["puissance"] * min(age, 1.0))), (255, 255, 255),
              midleft=(bx + bw + 12, by + bh // 2))

        # Rang : il apparaît quand la jauge est pleine.
        if age > 1.0:
            texte(screen, f_rank, tech["rang"], col, center=(W - 70, 70))
            texte(screen, f_small, "RANG", (200, 200, 220), center=(W - 70, 120))

        texte(screen, f_small, "Espace / clic : nouvelle technique", (150, 155, 185),
              center=(W // 2, H - 24))
        pygame.display.flip()


if __name__ == "__main__":
    main()
