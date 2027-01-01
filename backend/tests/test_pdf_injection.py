"""Audit F01 : un texte saisi ou importé n'est jamais du balisage ReportLab (<img> lirait une URL)."""

import io
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate

from app.services.rapports import _texte


def test_texte_neutralise_le_balisage_sauf_la_mise_en_forme_interne():
    assert _texte('<img src="http://x/y.png"/>') == '&lt;img src="http://x/y.png"/&gt;'
    assert _texte("R&D <b>gras</b> → ok") == "R&amp;D <b>gras</b> -> ok"
    assert _texte("<font color='red'>x</font>") == "&lt;font color='red'&gt;x&lt;/font&gt;"


def test_un_libelle_piege_ne_declenche_aucune_requete():
    requetes: list[str] = []

    class Sentinelle(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            requetes.append(self.path)
            self.send_response(404)
            self.end_headers()

        def log_message(self, *args):
            pass

    serveur = HTTPServer(("127.0.0.1", 0), Sentinelle)
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    try:
        piege = f'<img src="http://127.0.0.1:{serveur.server_port}/pixel.png" width="1" height="1"/> libellé'
        sortie = io.BytesIO()
        SimpleDocTemplate(sortie, pagesize=A4).build([Paragraph(_texte(piege), getSampleStyleSheet()["BodyText"])])
    finally:
        serveur.shutdown()
        fil.join()
    assert requetes == [] and sortie.getvalue().startswith(b"%PDF")
