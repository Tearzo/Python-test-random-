"""Inazuma — Éclair Éleven (version pygame, commentée)

Installation : pip install pygame
Lancement    : python inazuma_eclair_explique.py
Commandes    : clic / Espace / Entrée = super technique, Échap = quitter

PLAN DU PROGRAMME
-----------------
1. Constantes            : taille de la fenêtre, position du ballon.
2. Les éclairs           : algorithme de "déplacement du point médian".
3. Le décor              : ciel dégradé, nuages, terrain (dessinés UNE fois).
4. Le ballon             : cercle + pentagones qui tournent + halo lumineux.
5. Le titre animé        : zoom puis fondu.
6. La boucle principale  : à chaque image (60 fois/s) on lit les touches,
                           on met à jour les effets, puis on dessine tout.

IDÉE CLÉ DE L'ANIMATION
-----------------------
Un jeu/animation, c'est une boucle infinie qui répète :
    (a) lire les événements (clic, clavier)
    (b) mettre à jour l'état (positions, durées de vie, transparence)
    (c) dessiner l'état à l'écran
Chaque effet (éclair, étincelle, onde de choc) a une "vie" qui descend de 1
vers 0. Quand elle arrive à 0, l'effet est supprimé de la liste.
"""
import math
import random
import sys

import pygame

# ---------------------------------------------------------------------------
# 1. CONSTANTES
# ---------------------------------------------------------------------------
W, H = 960, 600                      # taille de la fenêtre en pixels
FPS = 60                             # images par seconde visées
GROUND_Y = int(H * 0.72)             # hauteur de la ligne où commence le terrain
BALL_X, BALL_Y, BALL_R = W // 2, int(H * 0.7), 45   # centre et rayon du ballon
# Rappel : dans pygame, l'origine (0, 0) est en HAUT à gauche et y augmente
# vers le BAS. C'est pour ça que le sol (GROUND_Y) a un y plus grand que le ciel.


# ---------------------------------------------------------------------------
# 2. LES ÉCLAIRS
# ---------------------------------------------------------------------------
def make_bolt(x1, y1, x2, y2, disp):
    """Fabrique la forme zigzaguante d'un éclair entre deux points.

    Algorithme du "déplacement du point médian" :
      - on part d'une ligne droite (2 points) ;
      - on coupe chaque segment en deux et on décale le milieu au hasard ;
      - on répète en divisant le décalage par 2 à chaque tour.
    Résultat : de grosses cassures au début, puis de plus en plus de petits
    détails, comme un vrai éclair.

    `disp` = amplitude du décalage de départ (plus grand = éclair plus tordu).
    Renvoie une liste de points (x, y) à relier par des segments.
    """
    pts = [(x1, y1), (x2, y2)]
    for _ in range(6):                       # 6 subdivisions => 65 points
        new = [pts[0]]
        for a, b in zip(pts, pts[1:]):       # on parcourt chaque segment a -> b
            # milieu du segment + un décalage aléatoire
            mx = (a[0] + b[0]) / 2 + (random.random() - 0.5) * disp
            my = (a[1] + b[1]) / 2 + (random.random() - 0.5) * disp * 0.5
            new += [(mx, my), b]
        pts = new
        disp /= 2                            # les détails suivants sont plus fins
    return pts


class Bolt:
    """Un éclair complet : un tronc principal + 3 petites branches."""

    def __init__(self, x1, y1, x2, y2, width, disp, life=1.0):
        self.pts = make_bolt(x1, y1, x2, y2, disp)       # le tronc
        self.branches = []
        for _ in range(3):
            # On choisit un point du tronc (ni trop haut ni trop bas) ...
            sx, sy = random.choice(self.pts[len(self.pts) // 5: -len(self.pts) // 5])
            # ... et on lance une branche vers un point aléatoire plus bas.
            ex = sx + (random.random() - 0.5) * W * 0.25
            ey = sy + random.random() * H * 0.15 + 30
            self.branches.append(make_bolt(sx, sy, ex, ey, disp * 0.4))
        self.width = width
        self.life = life        # 1.0 = tout neuf, 0.0 = disparu

    def draw(self, fx):
        """Dessine l'éclair sur la surface `fx` (la couche de lumière).

        On trace chaque ligne 3 fois, de la plus large à la plus fine :
          - un halo large et sombre-orangé (la "lueur"),
          - un cœur jaune clair,
          - un centre blanc très fin.
        C'est ce qui donne l'impression d'un éclair qui brille.
        Toutes les couleurs sont multipliées par `a` (la vie restante) :
        plus l'éclair vieillit, plus il s'éteint.
        """
        a = max(self.life, 0)
        for path, w in [(self.pts, self.width)] + [(b, self.width * 0.5) for b in self.branches]:
            w = max(1, w * (0.5 + a * 0.5))          # l'éclair s'affine en vieillissant
            halo = (int(120 * a), int(80 * a), 0)
            core = (int(255 * a), int(236 * a), int(150 * a))
            white = (int(255 * a),) * 3
            pygame.draw.lines(fx, halo, False, path, int(w * 5))
            pygame.draw.lines(fx, core, False, path, int(w * 2) + 1)
            pygame.draw.lines(fx, white, False, path, max(1, int(w * 0.8)))


# ---------------------------------------------------------------------------
# 3. LE DÉCOR (construit une seule fois, puis réutilisé à chaque image)
# ---------------------------------------------------------------------------
def build_background():
    """Dessine le ciel dégradé et le terrain de foot dans une image fixe.

    Dessiner un dégradé pixel par pixel est lent. On le fait donc une seule
    fois au démarrage, et ensuite on se contente de "coller" l'image finie
    (blit) à chaque image de l'animation.
    """
    bg = pygame.Surface((W, H))
    for y in range(H):                               # une ligne horizontale par y
        t = y / H                                    # 0.0 (haut) -> 1.0 (bas)
        if t < 0.6:                                  # ciel : bleu nuit -> violet
            k = t / 0.6
            c = (5 + 21 * k, 7 + 9 * k, 26 + 38 * k)
        else:                                        # horizon -> vert sombre
            k = (t - 0.6) / 0.4
            c = (26 - 15 * k, 16 + 26 * k, 64 - 38 * k)
        pygame.draw.line(bg, c, (0, y), (W, y))
    # Pelouse + lignes blanches du terrain (ligne médiane et rond central)
    pygame.draw.rect(bg, (13, 58, 34), (0, GROUND_Y, W, H - GROUND_Y))
    line = (60, 120, 85)
    pygame.draw.line(bg, line, (0, GROUND_Y), (W, GROUND_Y), 2)
    pygame.draw.line(bg, line, (W // 2, GROUND_Y), (W // 2, H), 2)
    pygame.draw.ellipse(bg, line, (W // 2 - W * 0.22, GROUND_Y + 25, W * 0.44, 110), 2)
    return bg


def build_clouds():
    """Crée une couche de nuages violets semi-transparents.

    Chaque nuage = une pile de cercles de plus en plus petits et très
    transparents (alpha = 9 sur 255). En s'empilant, ils forment un flou doux
    plus épais au centre. SRCALPHA = la surface gère la transparence.
    """
    layer = pygame.Surface((W, H), pygame.SRCALPHA)
    for _ in range(7):
        cx, cy = random.randint(0, W), random.randint(int(H * 0.05), int(H * 0.4))
        r = random.randint(110, 220)
        for i in range(12):
            rr = r * (1 - i / 12)
            pygame.draw.circle(layer, (90, 70, 160, 9), (cx, cy), int(rr))
    return layer


# ---------------------------------------------------------------------------
# 4. LE BALLON
# ---------------------------------------------------------------------------
def draw_ball(screen, fx, t, kick):
    """Dessine le ballon.

    t    : temps écoulé (sert à le faire flotter et tourner)
    kick : intensité de "l'impact" (1.0 juste après un tir, puis redescend à 0)
    """
    # Le ballon flotte doucement (sinus) et saute vers le haut pendant l'impact.
    y = BALL_Y - math.sin(t * 2) * 4 - kick * BALL_R * 0.3

    # Halo orange : des cercles concentriques de plus en plus clairs vers le
    # centre. Dessinés sur `fx`, la couche de lumière (voir boucle principale).
    # Le halo grossit et brille davantage quand `kick` est élevé.
    for i in range(14):
        k = i / 14
        rad = int(BALL_R * (2.8 + kick * 2) * (1 - k))
        v = int((30 + 50 * kick) * (k + 0.2))
        pygame.draw.circle(fx, (v, int(v * 0.7), 0), (BALL_X, int(y)), rad)

    # Le ballon blanc
    pygame.draw.circle(screen, (255, 255, 255), (BALL_X, int(y)), BALL_R)

    # Motif noir : un pentagone central + 5 traits + 5 petites taches au bord.
    # `rot` fait tourner l'ensemble ; on calcule les points avec cos/sin
    # (trigonométrie : un point sur un cercle de rayon R à l'angle a est
    #  (cx + cos(a)·R, cy + sin(a)·R)). 2π/5 = angle entre deux sommets.
    rot = t * 0.8 + kick * 3
    pent = [(BALL_X + math.cos(rot + i * 2 * math.pi / 5 - math.pi / 2) * BALL_R * 0.38,
             y + math.sin(rot + i * 2 * math.pi / 5 - math.pi / 2) * BALL_R * 0.38) for i in range(5)]
    pygame.draw.polygon(screen, (34, 34, 34), pent)
    for i in range(5):
        a = rot + i * 2 * math.pi / 5 - math.pi / 2
        p1 = (BALL_X + math.cos(a) * BALL_R * 0.38, y + math.sin(a) * BALL_R * 0.38)
        p2 = (BALL_X + math.cos(a) * BALL_R * 0.85, y + math.sin(a) * BALL_R * 0.85)
        pygame.draw.line(screen, (34, 34, 34), p1, p2, 2)
        pygame.draw.circle(screen, (34, 34, 34),
                           (int(BALL_X + math.cos(a) * BALL_R * 0.98), int(y + math.sin(a) * BALL_R * 0.98)),
                           int(BALL_R * 0.22))

    # Teinte jaune électrique par-dessus le ballon, proportionnelle à `kick`.
    if kick > 0.02:
        tint = pygame.Surface((BALL_R * 2, BALL_R * 2), pygame.SRCALPHA)
        pygame.draw.circle(tint, (255, 210, 40, int(150 * kick)), (BALL_R, BALL_R), BALL_R)
        screen.blit(tint, (BALL_X - BALL_R, int(y) - BALL_R))


# ---------------------------------------------------------------------------
# 5. LE TITRE ANIMÉ
# ---------------------------------------------------------------------------
def draw_title(screen, font, shadow_font, age):
    """Affiche « ÉCLAIR ÉLEVEN ! » avec une petite animation de 1,6 seconde.

    age : secondes écoulées depuis le tir (None = pas de titre à afficher).
    On convertit l'âge en progression p (0 -> 1) puis on joue sur 2 valeurs :
      scale : taille du texte, alpha : opacité.
      0 – 15 %  : le texte apparaît en grossissant (0.4 -> 1.15)
      15 – 30 % : il se tasse un peu (1.15 -> 1.0)  => effet "pop"
      30 – 80 % : il reste affiché
      80 – 100 %: il grossit légèrement en disparaissant en fondu
    """
    if age is None or age > 1.6:
        return
    p = age / 1.6
    if p < 0.15:
        scale, alpha = 0.4 + (p / 0.15) * 0.75, p / 0.15
    elif p < 0.3:
        scale, alpha = 1.15 - ((p - 0.15) / 0.15) * 0.15, 1
    elif p < 0.8:
        scale, alpha = 1, 1
    else:
        scale, alpha = 1 + (p - 0.8) * 0.25, 1 - (p - 0.8) / 0.2
    text = "ÉCLAIR ÉLEVEN !"
    # On dessine d'abord l'ombre rouge (décalée de 5 px), puis le texte blanc.
    base = pygame.Surface(font.size(text), pygame.SRCALPHA)
    base.blit(shadow_font.render(text, True, (198, 40, 40)), (5, 5))
    base.blit(font.render(text, True, (255, 255, 255)), (0, 0))
    w, h = base.get_size()
    # smoothscale redimensionne l'image ; set_alpha règle la transparence.
    img = pygame.transform.smoothscale(base, (max(1, int(w * scale)), max(1, int(h * scale))))
    img.set_alpha(int(255 * alpha))
    screen.blit(img, img.get_rect(center=(W // 2, int(H * 0.2))))


# ---------------------------------------------------------------------------
# 6. LA BOUCLE PRINCIPALE
# ---------------------------------------------------------------------------
def main():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Inazuma — Éclair Éleven")
    clock = pygame.time.Clock()           # sert à limiter la vitesse à 60 FPS
    font = pygame.font.SysFont("impact,arialblack,arial", 80, italic=True)
    shadow_font = pygame.font.SysFont("impact,arialblack,arial", 80, italic=True)
    hint_font = pygame.font.SysFont("arial", 18)
    hint = hint_font.render("Clic / Espace : lancer la super technique", True, (255, 244, 194))

    background, clouds = build_background(), build_clouds()

    # `fx` = la COUCHE DE LUMIÈRE. Elle est noire au départ et on y dessine
    # tout ce qui doit briller (éclairs, halo, onde de choc, étincelles).
    # Ensuite on la superpose à la scène en mode ADDITIF (BLEND_ADD) : les
    # couleurs s'additionnent au lieu de se remplacer, donc le noir ne change
    # rien et les couleurs claires "éclairent" ce qu'il y a dessous.
    fx = pygame.Surface((W, H))

    # Surface blanc-crème plein écran, utilisée pour l'effet de flash.
    flash_surf = pygame.Surface((W, H))
    flash_surf.fill((255, 250, 220))

    # --- L'état de l'animation ---
    bolts, parts, waves = [], [], []   # éclairs, particules, ondes de choc
    flash = shake = kick = 0.0         # intensités (elles redescendent vers 0)
    title_age = None                   # âge du titre (None = caché)
    t = 0.0                            # temps total écoulé
    frame = 0                          # compteur d'images
    auto = 0                           # compteur pour le tir automatique
    cloud_x = 0.0                      # décalage des nuages (ils défilent)

    def strike():
        """LA SUPER TECHNIQUE : on déclenche tous les effets d'un coup."""
        nonlocal flash, shake, kick, title_age
        # 6 gros éclairs qui tombent du haut de l'écran vers le ballon
        for _ in range(6):
            bolts.append(Bolt(random.randint(int(W * .15), int(W * .85)), -20,
                              BALL_X + random.uniform(-BALL_R, BALL_R) / 2, BALL_Y,
                              2.5 + random.random() * 3, H * 0.22))
        flash, shake, kick = 1.0, 16.0, 1.0   # flash blanc, secousse, impact
        # 2 ondes de choc qui partent du ballon : [rayon, opacité]
        waves.extend([[BALL_R, 1.0], [BALL_R * 0.6, 1.0]])
        # 90 particules lancées dans toutes les directions.
        # Chacune = [x, y, vitesse_x, vitesse_y, vie, couleur]
        for _ in range(90):
            a, s = random.random() * math.tau, 2 + random.random() * 9
            parts.append([BALL_X, BALL_Y, math.cos(a) * s, math.sin(a) * s - 2, 1.0,
                          random.choice([(255, 242, 168), (255, 179, 0)])])
        title_age = 0.0                       # le titre commence à s'animer

    def spark():
        """Petit éclair discret autour du ballon (ambiance au repos)."""
        a = random.random() * math.tau
        d = 1.8 + random.random()
        b = Bolt(BALL_X + math.cos(a) * BALL_R, BALL_Y + math.sin(a) * BALL_R,
                 BALL_X + math.cos(a) * BALL_R * d, BALL_Y + math.sin(a) * BALL_R * d,
                 1.2, BALL_R * 0.6, life=0.6)
        bolts.append(b)

    running = True
    while running:
        # `dt` = temps écoulé depuis l'image précédente (en secondes).
        # clock.tick(FPS) attend ce qu'il faut pour rester à 60 images/s.
        dt = clock.tick(FPS) / 1000
        t += dt

        # (a) ÉVÉNEMENTS : fermeture, Échap, clic ou Espace/Entrée
        for e in pygame.event.get():
            if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                running = False
            elif e.type == pygame.MOUSEBUTTONDOWN or (
                    e.type == pygame.KEYDOWN and e.key in (pygame.K_SPACE, pygame.K_RETURN)):
                strike()

        # (b)+(c) MISE À JOUR ET DESSIN
        # On dessine tout sur `scene`, puis on affichera `scene` à l'écran avec
        # un petit décalage aléatoire (la secousse) — d'où cette surface
        # intermédiaire.
        scene = pygame.Surface((W, H))
        scene.blit(background, (0, 0))
        cloud_x = (cloud_x + 0.3) % W              # les nuages avancent de 0,3 px/image
        for off in (cloud_x, cloud_x - W):         # 2 copies côte à côte => défilement sans fin
            scene.blit(clouds, (off, 0))
        fx.fill((0, 0, 0))                          # on efface la couche de lumière
        draw_ball(scene, fx, t, kick)

        # Éclairs : on les dessine, on leur retire de la vie (0.045 par image,
        # donc ~22 images ≈ 0,4 s), puis on retire ceux qui sont éteints.
        for b in bolts:
            b.draw(fx)
            b.life -= 0.045
        bolts[:] = [b for b in bolts if b.life > 0]

        # Ondes de choc : cercles qui grandissent et s'estompent
        for w in waves:
            col = (int(255 * w[1]), int(220 * w[1]), int(80 * w[1]))
            pygame.draw.circle(fx, col, (BALL_X, BALL_Y), int(w[0]), max(1, int(6 * w[1])))
            w[0] += max(W, H) * 0.02               # le rayon augmente
            w[1] -= 0.025                          # l'opacité baisse
        waves[:] = [w for w in waves if w[1] > 0]

        # Particules : de la physique simple
        #   position += vitesse ; vitesse_y += gravité ; vie -= usure
        for p in parts:
            p[0] += p[2]; p[1] += p[3]; p[3] += 0.18; p[4] -= 0.02
            c = tuple(int(v * max(p[4], 0)) for v in p[5])   # s'éteint avec la vie
            pygame.draw.rect(fx, c, (p[0], p[1], 3, 3))
        parts[:] = [p for p in parts if p[4] > 0]

        # On superpose la couche de lumière en mode additif => ça brille !
        scene.blit(fx, (0, 0), special_flags=pygame.BLEND_ADD)

        # Flash blanc : un écran crème dont l'opacité redescend vite vers 0
        if flash > 0:
            flash_surf.set_alpha(int(255 * flash * 0.85))
            scene.blit(flash_surf, (0, 0))
            flash -= 0.06

        # Secousse d'écran : décalage aléatoire de la scène, qui s'amortit
        # (shake *= 0.88 à chaque image).
        if shake > 0.3:
            ox, oy = random.uniform(-shake, shake) / 2, random.uniform(-shake, shake) / 2
            shake *= 0.88
        else:
            ox = oy = 0
        screen.fill((0, 0, 0))
        screen.blit(scene, (ox, oy))

        # Le titre et le texte d'aide ne tremblent pas : on les dessine après.
        if title_age is not None:
            title_age += dt
        draw_title(screen, font, shadow_font, title_age)
        screen.blit(hint, hint.get_rect(midbottom=(W // 2, H - 14)))
        pygame.display.flip()                       # affiche enfin l'image à l'écran

        # --- Évolutions de fin d'image ---
        kick *= 0.95                                # l'impact s'estompe doucement
        frame += 1
        if frame % 14 == 0:                         # un petit éclair toutes les 14 images
            spark()
        auto += 1
        if auto > 300:                              # 300 images ÷ 60 FPS = 5 secondes
            auto = 0
            strike()

    pygame.quit()
    sys.exit()


# Ce bloc ne s'exécute que si on lance CE fichier directement
# (et pas si un autre programme l'importe).
if __name__ == "__main__":
    main()
