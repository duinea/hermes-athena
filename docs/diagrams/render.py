"""Render the architecture PNGs with Pillow and the DejaVu Sans fonts."""

from functools import lru_cache
from math import atan2, cos, sin
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


WIDTH = 1920
DIR = Path(__file__).parent
FONTS = Path("/usr/share/fonts/truetype/dejavu")
INK = "#172A43"
MUTED = "#53647A"
PAGE = "#F1F4F8"
WHITE = "#FFFFFF"
BLUE = "#3159A4"
TEAL = "#00786D"
AMBER = "#95570C"
PURPLE = "#6547A7"


@lru_cache
def font(size, bold=False):
    filename = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(str(FONTS / filename), size)


def header(height, title, caption):
    image = Image.new("RGB", (WIDTH, height), PAGE)
    draw = ImageDraw.Draw(image)
    draw.text((63, 30), "HERMES / ATHENA", font=font(20, True), fill=BLUE)
    draw.text((61, 58), title, font=font(53, True), fill=INK)
    draw.text((65, 128), caption, font=font(24), fill=MUTED)
    return image, draw


def section(draw, top, bottom, title, accent, detail=""):
    draw.rounded_rectangle((53, top, WIDTH - 53, bottom), 20, fill=WHITE, outline="#D6DEE8", width=2)
    draw.rounded_rectangle((76, top + 23, 82, top + 52), 3, fill=accent)
    draw.text((97, top + 20), title, font=font(28, True), fill=INK)
    if detail:
        draw.text((98, top + 62), detail, font=font(19), fill=MUTED)


def node(draw, x, y, width, height, title, accent):
    left, top, right, bottom = draw.multiline_textbbox((0, 0), title, font=font(23, True), spacing=3)
    assert right - left <= width - 18 and bottom - top <= height - 12, title
    draw.rounded_rectangle((x, y, x + width, y + height), 12, fill="#F7FAFF", outline=accent, width=2)
    draw.multiline_text(
        (x + (width - right - left) / 2, y + (height - bottom - top) / 2),
        title, font=font(23, True), fill=INK, spacing=3, align="center",
    )


def arrow(draw, points, accent, label, label_position=None):
    draw.line(points, fill=accent, width=3, joint="curve")
    x, y = points[-1]
    prev_x, prev_y = points[-2]
    direction = atan2(y - prev_y, x - prev_x)
    draw.polygon(
        [(x, y), (x - 12 * cos(direction - .45), y - 12 * sin(direction - .45)),
         (x - 12 * cos(direction + .45), y - 12 * sin(direction + .45))],
        fill=accent,
    )
    if label_position is None:
        label_position = ((points[0][0] + x) / 2, y)
    label_x, label_y = label_position
    left, top, right, bottom = draw.multiline_textbbox((0, 0), label, font=font(17, True), spacing=2)
    label_width, label_height = right - left, bottom - top
    if len(points) == 2:
        assert label_width + 40 <= abs(points[0][0] - x), label
    draw.rounded_rectangle(
        (label_x - label_width / 2 - 7, label_y - label_height / 2 - 5,
         label_x + label_width / 2 + 7, label_y + label_height / 2 + 5),
        5, fill=WHITE,
    )
    draw.multiline_text(
        (label_x - (right + left) / 2, label_y - (bottom + top) / 2), label,
        font=font(17, True), spacing=2, fill=accent, align="center",
    )


def rail(draw, y, nodes, labels, accent):
    assert len(labels) == len(nodes) - 1
    card_width = {3: 338, 4: 260, 5: 213}[len(nodes)]
    start, end = 82, WIDTH - 82
    step = (end - start - card_width) / (len(nodes) - 1)
    xs = [round(start + i * step) for i in range(len(nodes))]
    for x, title in zip(xs, nodes):
        node(draw, x, y, card_width, 72, title, accent)
    for x, next_x, label in zip(xs, xs[1:], labels):
        arrow(draw, [(x + card_width, y + 36), (next_x, y + 36)], accent, label)
    return [x + card_width // 2 for x in xs]


def data_flow():
    image, draw = header(1384, "Cum circulă datele", "Arhitectura țintă · HTTP, transferul semnat și rezultatele analizei")

    section(draw, 177, 461, "Intrarea HTTP în laborator", BLUE)
    node(draw, 86, 290, 238, 70, "Browser", BLUE)
    node(draw, 576, 269, 280, 130, "Traefik", BLUE)
    arrow(draw, [(324, 325), (576, 325)], BLUE, "127.0.0.1:8088")
    for y, app, accent in ((253, "Hermes", TEAL), (350, "Athena", PURPLE)):
        node(draw, 1235, y, 225, 65, "Nginx\nUI " + app, accent)
        node(draw, 1612, y, 225, 65, "API " + app, accent)
        arrow(draw, [(856, y + 32), (1235, y + 32)], accent, app.lower() + ".localhost")
        arrow(draw, [(1460, y + 32), (1612, y + 32)], accent, "/api/")

    section(draw, 479, 670, "Hermes · colectare și export", TEAL,
            "Workerul înregistrează revizia și outbox-ul. Un job separat pregătește exportul.")
    rail(draw, 575, ["Surse publice", "Worker Hermes", "Oracle Hermes", "Worker de export"],
         ["articol HTML", "text, hash și outbox", "job și revizii"], TEAL)

    section(draw, 688, 881, "Transfer manual · ZIP semnat", AMBER,
            "Browserul descarcă arhiva prin GET /api/exports/{key}/download. Operatorul selectează fișierul pentru import în Athena.")
    rail(draw, 785, ["Worker de\nexport", "Volum Hermes", "API Hermes", "Browser", "API Athena"],
         ["scrie ZIP-ul", "citește ZIP-ul", "ZIP semnat", "ZIP · POST\n/api/imports"], AMBER)

    section(draw, 899, 1327, "Athena · de la import la graf", PURPLE,
            "API-ul verifică semnătura și înregistrează documentul și jobul de analiză.")
    xs = rail(draw, 1000, ["API Athena", "Oracle Athena", "Worker Athena", "Ollama · GPU local"],
              ["revizie + job", "text + job", "text + schemă JSON"], PURPLE)
    arrow(draw, [(xs[3], 1072), (xs[3], 1118), (xs[2], 1118), (xs[2], 1072)],
          PURPLE, "afirmații JSON", ((xs[2] + xs[3]) / 2, 1118))
    draw.text((97, 1167), "Publicarea rezultatului", font=font(22, True), fill=INK)
    rail(draw, 1218, ["Worker Athena", "Oracle Athena", "API Athena", "UI Athena"],
         ["afirmații și citate", "graf și dovezi", "răspuns /api/graph"], PURPLE)
    draw.text((64, 1345), "Săgețile indică direcția datelor. Componentele se repetă când participă la mai multe etape.",
              font=font(17), fill=MUTED)
    image.save(DIR / "flux-date-hermes-athena.png", optimize=True)


def operations_flow():
    image, draw = header(1732, "De la click la instalare", "Arhitectura țintă · acțiuni din browser și automatizare pe mediul selectat")

    section(draw, 177, 365, "Pregătește nodul", BLUE,
            "Consola rulează independent de cluster. Ansible configurează prin SSH nodul pornit și înrolat.")
    rail(draw, 270, ["Operator", "Semaphore UI", "Ansible", "Nod Linux"],
         ["click pe formular", "inventar + playbook", "configurare prin SSH"], BLUE)

    section(draw, 382, 570, "Construiește release", TEAL,
            "Cosign semnează inventarul care leagă imaginile și fișierele de distribuție de commitul testat.")
    rail(draw, 477, ["Semaphore UI", "GitHub Actions", "Buildah + Skopeo", "GHCR"],
         ["cerere de build", "commit testat", "imagini OCI"], TEAL)

    section(draw, 588, 874, "Instalează sau actualizează", BLUE,
            "În mediul conectat, containerd preia imaginile aprobate din GHCR după digest.")
    rail(draw, 687, ["Semaphore UI", "Git de deployment", "Argo CD", "Kubernetes"],
         ["promovare aprobată", "revizie + digesturi", "resurse și joburi"], BLUE)

    rail(draw, 785, ["GHCR", "containerd", "Podul aplicației"],
         ["straturi OCI verificate", "sistem de fișiere al containerului"], BLUE)

    section(draw, 892, 1180, "Importă software în Athena offline", PURPLE,
            "Importul încarcă imaginile verificate direct în containerd înainte de sincronizarea Argo CD.")
    rail(draw, 987, ["Pachet software", "Import local", "Git intern", "Argo CD Athena"],
         ["pachet și semnătură", "revizie verificată", "configurație locală"], PURPLE)

    rail(draw, 1085, ["Import local", "containerd Athena", "Podul Athena"],
         ["imagini din pachet", "sistem de fișiere al containerului"], PURPLE)

    section(draw, 1198, 1680, "Backup și verificarea stării", AMBER,
            "Din browser pornești un backup sau verifici ultimul rezultat și alertele.")
    rail(draw, 1297, ["Semaphore UI", "Job Oracle RMAN", "Stocare externă"],
         ["click sau programare", "backup criptat"], AMBER)
    rail(draw, 1410, ["Aplicații și noduri", "Prometheus", "Grafana"],
         ["metrici API, joburi și GPU", "serii de timp"], BLUE)

    rail(draw, 1550, ["Poduri Athena", "Alloy", "Loki local", "Grafana Explore"],
         ["loguri JSON", "loguri colectate", "rezultate după ID"], PURPLE)

    draw.text((64, 1700), "Transferul de software către segmentul Athena folosește un pachet distinct de ZIP-ul de articole.",
              font=font(17), fill=MUTED)
    image.save(DIR / "flux-operare-din-browser.png", optimize=True)


if __name__ == "__main__":
    data_flow()
    operations_flow()
