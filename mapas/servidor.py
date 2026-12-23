"""Editor de mapas para agentes de IA.

Sem argumentos, e um servidor MCP pela entrada e saida padrao (o .mcp.json da raiz ja aponta para ca).
No terminal:  python mapas/servidor.py ver '{"area": [32340, 32200, 32380, 32240], "z": 7}'
"""
import base64
import json
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ferramentas import FERRAMENTAS, chamar  # noqa: E402
from otbm import ErroMapa  # noqa: E402
from projeto import PROJETOS  # noqa: E402

VERSOES = ("2025-06-18", "2025-03-26", "2024-11-05")
AJUDA = ("Editor do mapa do Tibia (Kaleria HostServer). Comece por guia. Fluxo: criar_mapa; depois copiar (lugar que existe), desenhar (planta em texto) "
         "ou gerar (lugar novo); decorar e povoar; ligar e missao; ver a cada etapa; validar; exportar. apagar remove, também do mapa do jogo. O arquivo original nunca muda.")


def responder(p):
    metodo, args = p.get("method"), p.get("params") or {}
    if metodo == "initialize":
        v = args.get("protocolVersion")
        return {"protocolVersion": v if v in VERSOES else VERSOES[0], "capabilities": {"tools": {}},
                "serverInfo": {"name": "kaleria-mapas", "version": "1.0.0"}, "instructions": AJUDA}
    if metodo == "ping":
        return {}
    if metodo == "tools/list":
        return {"tools": [{"name": n, "description": f["descricao"], "inputSchema": f["schema"],
                           "annotations": {"readOnlyHint": f["le"], "openWorldHint": False}} for n, f in FERRAMENTAS.items()]}
    if metodo == "tools/call":
        try:
            r, erro = chamar(args.get("name"), args.get("arguments") or {}), False
        except ErroMapa as e:
            r, erro = str(e), True
        except Exception as e:
            traceback.print_exc()
            r, erro = f"Erro no editor: {type(e).__name__}: {e}", True
        c = {"type": "image", "data": base64.b64encode(r).decode(), "mimeType": "image/png"} if isinstance(r, bytes) else {"type": "text", "text": r}
        return {"content": [c], "isError": erro}
    return None


def servir():
    sys.stdin.reconfigure(encoding="utf-8")
    saida = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
    sys.stdout = sys.stderr  # um print perdido estragaria o protocolo
    for linha in sys.stdin:
        if not linha.strip():
            continue
        try:
            p = json.loads(linha)
        except ValueError:
            p, r = {"id": None}, {"error": {"code": -32700, "message": "JSON inválido"}}
        else:
            if not isinstance(p, dict) or "id" not in p:  # aviso: nao tem resposta
                continue
            r = responder(p)
            r = {"result": r} if r is not None else {"error": {"code": -32601, "message": f"Método desconhecido: {p.get('method')}"}}
        saida.write(json.dumps({"jsonrpc": "2.0", "id": p["id"], **r}, ensure_ascii=False) + "\n")
        saida.flush()


def terminal(nome, texto):
    """Uma ferramenta por vez. Os argumentos vem em JSON, no comando ou, com '-', pela entrada."""
    sys.stdout.reconfigure(encoding="utf-8")
    if nome in ("-h", "--help", "ajuda"):
        for n, f in FERRAMENTAS.items():
            print(f"{n}({', '.join(f['schema']['properties'])})\n    {f['descricao']}")
        return 0
    try:
        args = json.loads(sys.stdin.buffer.read().decode("utf-8") if texto == "-" else texto)
        r = chamar(nome, args)
    except (ErroMapa, ValueError) as e:
        print(e)
        return 1
    if isinstance(r, bytes):
        os.makedirs(PROJETOS, exist_ok=True)
        arq = os.path.join(PROJETOS, "ver.png")
        with open(arq, "wb") as f:
            f.write(r)
        r = f"Imagem em {arq}"
    print(r)
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(terminal(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "{}"))
    servir()
