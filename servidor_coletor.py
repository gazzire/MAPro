"""Servidor coletor do MAPro na nuvem, padrao omkarcloud.

A pessoa nao baixa nada: aperta Fazer a consulta na pagina e este
servidor coleta no Google por tras, devolvendo as empresas para a
area de escolha. Um bairro por vez, limite por hora, parada honesta
em bloqueio do Google, sem vazio fingido e sem guardar dado de
ninguem: o banco de cada consulta nasce e morre no pedido.
"""
import json
import os
import re
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import gleads

# Um pedido de consulta tem quatro campos curtos; o resto e abuso.
MAXIMO_PEDIDO = 4096
TRAVA = threading.Lock()
CONSULTAS = []
LIMITE_CONSULTAS_HORA = max(1, int(os.environ.get("MAPRO_CONSULTAS_HORA", "6")))


def origem_permitida(origem):
    extras = [o.strip() for o in os.environ.get("MAPRO_ORIGENS", "").split(",") if o.strip()]
    # O Render informa de quem e a copia: o coletor so atende a pagina do dono.
    dono = os.environ.get("RENDER_GIT_REPO_SLUG", "gazzire/MAPro").split("/")[0].lower()
    if dono == "gazzire":
        extras.append("https://mapro.gazire.com.br")
    if origem in extras or origem == "https://" + dono + ".github.io":
        return origem
    if re.fullmatch(r"http://(127\.0\.0\.1|localhost)(:\d+)?", origem or ""):
        return origem
    return ""


def pode_consultar(agora=None):
    agora = agora or time.time()
    CONSULTAS[:] = [t for t in CONSULTAS if t > agora - 3600]
    return len(CONSULTAS) < LIMITE_CONSULTAS_HORA


def consultar(dados, coletor=None):
    """Coleta de verdade e devolve empresas; bloqueio vira erro honesto."""
    if not pode_consultar():
        raise gleads.BloqueioDetectado(
            "Limite de " + str(LIMITE_CONSULTAS_HORA) +
            " consultas por hora do servidor atingido. Tente de novo mais tarde.")
    CONSULTAS.append(time.time())
    # A lista do Google ja traz telefone, nota, endereco e site: segundos, nao minutos.
    dados = dict(dados, modo=dados.get("modo") or "r\u00e1pido")
    with tempfile.TemporaryDirectory() as pasta:
        con = gleads.conectar(os.path.join(pasta, "consulta.db"))
        try:
            return gleads.consultar_local(con, dados, coletor=coletor)
        finally:
            con.close()


class Manipulador(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def responder_json(self, dados, status=200):
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        origem = origem_permitida(self.headers.get("Origin") or "")
        if origem:
            self.send_header("Access-Control-Allow-Origin", origem)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_OPTIONS(self):
        self.responder_json({"ok": True})

    def do_GET(self):
        if urlparse(self.path).path in ("/", "/api/saude"):
            self.responder_json({"ok": True, "maproServidor": True,
                                 "limiteConsultasHora": LIMITE_CONSULTAS_HORA})
        else:
            self.responder_json({"ok": False, "erro": "Caminho nao existe."}, status=404)

    def do_POST(self):
        try:
            tamanho = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            tamanho = -1
        if not 0 <= tamanho <= MAXIMO_PEDIDO:
            self.close_connection = True
            self.responder_json({"ok": False, "coletou": False,
                                 "erro": "Pedido grande demais."}, status=413)
            return
        # Le antes de recusar e antes da trava: quem manda devagar nao segura a fila.
        corpo = self.rfile.read(tamanho)
        # Sem origem tambem nao entra: a pagina do dono sempre se identifica.
        if not origem_permitida(self.headers.get("Origin")):
            self.responder_json({"ok": False, "coletou": False,
                                 "erro": "Este coletor é de outra conta. Ligue o seu."},
                                status=403)
            return
        if urlparse(self.path).path != "/api/consultar":
            self.responder_json({"ok": False, "erro": "Caminho nao existe."}, status=404)
            return
        try:
            pedido = json.loads(corpo.decode("utf-8") or "{}")
        except (ValueError, RecursionError):
            pedido = None
        if not isinstance(pedido, dict) or not all(isinstance(v, str) for v in pedido.values()):
            self.responder_json({"ok": False, "coletou": False,
                                 "erro": "Pedido incompleto."}, status=400)
            return
        if not TRAVA.acquire(blocking=False):
            self.responder_json(
                {"ok": False, "coletou": False,
                 "erro": "Ja tem uma consulta rodando no servidor. "
                         "Espere ela terminar e aperte de novo."}, status=429)
            return
        try:
            self.responder_json(consultar(pedido))
        except gleads.BloqueioDetectado as erro:
            self.responder_json({"ok": False, "coletou": False, "erro": str(erro)},
                                status=502)
        except (gleads.ColetorIndisponivel, ValueError) as erro:
            self.responder_json({"ok": False, "coletou": False, "erro": str(erro)},
                                status=502)
        finally:
            TRAVA.release()


def main():
    porta = int(os.environ.get("PORT", "10000"))
    servidor = ThreadingHTTPServer(("0.0.0.0", porta), Manipulador)
    print("MAPro servidor coletor na porta", porta, flush=True)
    servidor.serve_forever()


if __name__ == "__main__":
    main()
