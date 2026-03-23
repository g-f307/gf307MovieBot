import json
import os
import random
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = Path(os.getenv("DATA_PATH", str(BASE_DIR / "data" / "filmes.json")))
CURADORIA_PATH = Path(os.getenv("CURADORIA_PATH", str(BASE_DIR / "data" / "curadoria.json")))


def carregar_filmes() -> dict:
    if not DATA_PATH.exists():
        print("[curadoria] filmes.json não encontrado. Rode o bot_scraper primeiro.")
        return {}

    with open(DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def selecionar_filme(filmes: list, excluir_vistos: list) -> dict | None:
    # Filtra filmes já sugeridos anteriormente
    disponiveis = [f for f in filmes if f["url"] not in excluir_vistos]

    if not disponiveis:
        print("[curadoria] Todos os filmes do perfil já foram sugeridos. Resetando histórico.")
        disponiveis = filmes

    if not disponiveis:
        return None

    # Ordena por nota e pega os top 10 para sortear
    # Isso evita sempre sugerir o mesmo filme mas mantém qualidade
    top = sorted(disponiveis, key=lambda x: x["nota"], reverse=True)[:10]
    return random.choice(top)


def carregar_historico() -> dict:
    if not CURADORIA_PATH.exists():
        return {"historico": [], "ultima_curadoria": None, "por_perfil": {}}

    with open(CURADORIA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def salvar_historico(historico: dict):
    with open(CURADORIA_PATH, "w", encoding="utf-8") as f:
        json.dump(historico, f, ensure_ascii=False, indent=2)


def gerar_curadoria(perfil_solicitado: str = None) -> dict | None:
    dados = carregar_filmes()
    if not dados:
        return None

    historico = carregar_historico()
    vistos = historico.get("historico", [])
    por_perfil = historico.get("por_perfil", {})

    perfis_disponiveis = list(dados.get("perfis", {}).keys())
    if not perfis_disponiveis:
        print("[curadoria] Nenhum perfil encontrado nos dados.")
        return None

    # Usa o perfil solicitado ou rotaciona automaticamente
    if perfil_solicitado and perfil_solicitado in perfis_disponiveis:
        perfil_escolhido = perfil_solicitado
    else:
        # Rotação: escolhe o perfil com menos sugestões recentes
        perfil_escolhido = min(
            perfis_disponiveis,
            key=lambda p: por_perfil.get(p, 0)
        )

    filmes_do_perfil = dados["perfis"].get(perfil_escolhido, [])
    if not filmes_do_perfil:
        print(f"[curadoria] Nenhum filme encontrado para o perfil '{perfil_escolhido}'.")
        return None

    filme = selecionar_filme(filmes_do_perfil, vistos)
    if not filme:
        return None

    # Atualiza histórico
    vistos.append(filme["url"])
    por_perfil[perfil_escolhido] = por_perfil.get(perfil_escolhido, 0) + 1

    historico["historico"] = vistos[-100:]  # Mantém só os últimos 100
    historico["por_perfil"] = por_perfil
    historico["ultima_curadoria"] = datetime.now().isoformat()
    historico["ultimo_filme"] = filme

    salvar_historico(historico)

    print(f"[curadoria] Filme selecionado: {filme['titulo']} ({filme['nota']}) — perfil: {perfil_escolhido}")
    return filme


if __name__ == "__main__":
    print(f"[curadoria] Iniciando — {datetime.now()}")
    filme = gerar_curadoria()
    if filme:
        print(f"[curadoria] Sugestão do dia: {filme['titulo']} | Nota: {filme['nota']} | Votos: {filme['votos']}")
    else:
        print("[curadoria] Nenhum filme disponível para sugestão.")