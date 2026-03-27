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
        return {}
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def carregar_historico() -> dict:
    if not CURADORIA_PATH.exists():
        return {"historico": [], "ultima_curadoria": None, "por_perfil": {}}
    with open(CURADORIA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def salvar_historico(historico: dict):
    with open(CURADORIA_PATH, "w", encoding="utf-8") as f:
        json.dump(historico, f, ensure_ascii=False, indent=2)


def gerar_curadoria(genero: str = None, epoca: str = None, estilo: str = None) -> dict | None:
    dados = carregar_filmes()
    if not dados or not dados.get("perfis"):
        return None

    historico = carregar_historico()
    vistos = historico.get("historico", [])
    por_perfil = historico.get("por_perfil", {})

    # ── 1. Filtro de Gênero ──
    if genero and genero in dados["perfis"]:
        perfil_escolhido = genero
    else:
        perfil_escolhido = random.choice(list(dados["perfis"].keys()))
        
    filmes_base = dados["perfis"].get(perfil_escolhido, [])
    if not filmes_base:
        return None

    # ── 2. Filtro de Época ──
    filmes_filtrados = []
    if epoca and epoca != "qualquer":
        for f in filmes_base:
            ano = int(f.get("ano", 0)) if str(f.get("ano", "")).isdigit() else 0
            if epoca == "classico" and 0 < ano < 2000:
                filmes_filtrados.append(f)
            elif epoca == "anos2000" and 2000 <= ano <= 2019:
                filmes_filtrados.append(f)
            elif epoca == "lancamento" and ano >= 2020:
                filmes_filtrados.append(f)

    # Fallback: Se o filtro for muito restrito e não achar nada, ignora a época
    if not filmes_filtrados:
        filmes_filtrados = filmes_base

    # Remove filmes já sugeridos
    disponiveis = [f for f in filmes_filtrados if f["url"] not in vistos]
    if not disponiveis:
        disponiveis = filmes_filtrados  # Reseta se já viu todo o catálogo

    # ── 3. Filtro de Estilo ──
    if estilo == "aclamado":
        # Traz os filmes com mais votos para o topo
        disponiveis.sort(key=lambda x: x.get("votos", 0), reverse=True)
    elif estilo == "lado_b":
        # Traz os filmes mais obscuros (menos votos) para o topo
        disponiveis.sort(key=lambda x: x.get("votos", 0))
    else:
        random.shuffle(disponiveis)

    # Pega entre os top 5 da ordenação e escolhe um aleatório para manter a surpresa
    top_opcoes = disponiveis[:5]
    if not top_opcoes:
        return None
        
    filme = random.choice(top_opcoes)

    # ── Atualiza Histórico ──
    vistos.append(filme["url"])
    por_perfil[perfil_escolhido] = por_perfil.get(perfil_escolhido, 0) + 1

    historico["historico"] = vistos[-100:]  # Guarda apenas os últimos 100
    historico["por_perfil"] = por_perfil
    historico["ultima_curadoria"] = datetime.now().isoformat()
    historico["ultimo_filme"] = filme

    salvar_historico(historico)
    return filme

if __name__ == "__main__":
    filme = gerar_curadoria(genero="acao", epoca="qualquer", estilo="lado_b")
    print(filme['titulo'] if filme else "Sem resultados")