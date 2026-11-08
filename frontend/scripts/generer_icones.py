"""Icônes de l'application (écran d'accueil iPhone, manifest) dessinées à partir des couleurs de styles.css.

    python frontend/scripts/generer_icones.py      (Pillow : déjà installé avec ReportLab côté backend)

Produit frontend/public/{apple-touch-icon.png, icon-192.png, icon-512.png, icon-maskable-512.png}.
"""

from pathlib import Path

from PIL import Image, ImageDraw

ACCENT = (29, 92, 77)  # --accent
BLANC = (255, 255, 255)
SORTIE = Path(__file__).resolve().parent.parent / "public"


def dessiner(taille: int, marge: float) -> Image.Image:
    """Maison au trait blanc sur fond vert ; `marge` = part du côté laissée libre autour (zone sûre « maskable »)."""
    echelle = 4  # dessin en grand puis réduction : bords lissés
    t = taille * echelle
    image = Image.new("RGB", (t, t), ACCENT)
    d = ImageDraw.Draw(image)
    m = t * marge
    zone = t - 2 * m
    trait = round(zone * 0.075)

    def p(x: float, y: float) -> tuple[float, float]:
        return (m + x * zone, m + y * zone)

    d.line([p(0.12, 0.50), p(0.50, 0.18), p(0.88, 0.50)], fill=BLANC, width=trait, joint="curve")
    d.line([p(0.24, 0.42), p(0.24, 0.84), p(0.76, 0.84), p(0.76, 0.42)], fill=BLANC, width=trait, joint="curve")
    d.rounded_rectangle([p(0.42, 0.60), p(0.58, 0.84)], radius=trait * 0.4, fill=BLANC)
    for x, y in (p(0.12, 0.50), p(0.88, 0.50), p(0.24, 0.84), p(0.76, 0.84)):  # extrémités arrondies
        d.ellipse([x - trait / 2, y - trait / 2, x + trait / 2, y + trait / 2], fill=BLANC)
    return image.resize((taille, taille), Image.LANCZOS)


def main() -> None:
    SORTIE.mkdir(exist_ok=True)
    # iOS arrondit lui-même les coins : image carrée pleine
    dessiner(180, 0.16).save(SORTIE / "apple-touch-icon.png", optimize=True)
    dessiner(192, 0.16).save(SORTIE / "icon-192.png", optimize=True)
    dessiner(512, 0.16).save(SORTIE / "icon-512.png", optimize=True)
    dessiner(512, 0.24).save(SORTIE / "icon-maskable-512.png", optimize=True)  # Android : zone sûre de 80 %


if __name__ == "__main__":
    main()
