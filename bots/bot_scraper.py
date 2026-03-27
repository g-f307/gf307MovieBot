import json
import os
import time
from datetime import datetime
from pathlib import Path

import requests
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

load_dotenv()

TMDB_API_KEY = os.getenv("TMDB_API_KEY")
TMDB_BASE_URL = "https://www.themoviedb.org"
TMDB_API_URL = "https://api.themoviedb.org/3"

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = Path(os.getenv("DATA_PATH", str(BASE_DIR / "data" / "filmes.json")))

PAISES_PT = {
    "United States of America": "Estados Unidos",
    "United Kingdom": "Reino Unido",
    "France": "França",
    "Germany": "Alemanha",
    "Japan": "Japão",
    "Brazil": "Brasil",
    "Italy": "Itália",
    "Spain": "Espanha",
    "South Korea": "Coreia do Sul",
    "Mexico": "México",
    "Argentina": "Argentina",
    "Soviet Union": "União Soviética",
    "Belgium": "Bélgica",
    "Netherlands": "Países Baixos",
    "Canada": "Canadá",
    "Sweden": "Suécia",
    "Denmark": "Dinamarca",
    "Norway": "Noruega",
    "Australia": "Austrália",
    "China": "China",
    "India": "Índia",
}

PERFIS = {
    "terror_underground": {
        "genero_id": 27,
        "genero_nome": "Terror",
        "nota_minima": 7.0,      # Terror 7.0+ com muitos votos é garantia de qualidade (ex: A24)
        "votos_minimos": 800,    # Elimina o terror amador/trash
        "votos_maximos": 6000,   # Corta os mega sucessos como Invocação do Mal
        "descricao": "Terror aclamado pela crítica e prestigiado",
    },
    "drama_europeu": {
        "genero_id": 18,
        "genero_nome": "Drama",
        "nota_minima": 7.6,      # Régua altíssima (nível festival)
        "votos_minimos": 1000,
        "votos_maximos": 7000,
        "descricao": "Drama cult com status de obra-prima",
    },
    "scifi_cult": {
        "genero_id": 878,
        "genero_nome": "Ficção Científica",
        "nota_minima": 7.4,
        "votos_minimos": 1000,
        "votos_maximos": 7000,
        "descricao": "Sci-fi inteligente, cultuado e aclamado",
    },
    "comedia_indie": {
        "genero_id": 35,
        "genero_nome": "Comédia",
        "nota_minima": 7.3,
        "votos_minimos": 800,
        "votos_maximos": 5000,
        "descricao": "Comédia independente brilhante e fora do radar",
    },
}


# ── API REST: busca IDs filtrados ─────────────────────────────────────────────

def buscar_ids_por_perfil(perfil: dict) -> list:
    params = {
        "api_key": TMDB_API_KEY,
        "language": "pt-BR",
        "with_genres": perfil["genero_id"],
        "vote_average.gte": perfil["nota_minima"],
        "vote_count.gte": perfil["votos_minimos"],
        "vote_count.lte": perfil["votos_maximos"],
        "sort_by": "vote_average.desc",
        "without_genres": "16,10751,10770",  # Exclui animação, família e filmes de TV
        "with_original_language": "en|pt|fr|de|it|es|ja|ko",  # Idiomas relevantes
        "with_runtime.gte": 90,
        "page": 1,
    }

    try:
        response = requests.get(
            f"{TMDB_API_URL}/discover/movie",
            params=params,
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()
        filmes = data.get("results", [])
        print(f"[scraper] API retornou {len(filmes)} filmes para o perfil")
        return filmes
    except requests.RequestException as e:
        print(f"[scraper] Erro na API REST: {e}")
        return []


# ── Playwright: extrai detalhes de cada filme ─────────────────────────────────

def extrair_detalhes(page, filme_api: dict, perfil: dict, chave_perfil: str) -> dict | None:
    filme_id = filme_api.get("id")
    url_filme = f"{TMDB_BASE_URL}/movie/{filme_id}"

    try:
        print(f"[scraper] Playwright acessando: {url_filme}")
        page.goto(url_filme, wait_until="networkidle", timeout=60000)
        time.sleep(2)

        # ── Título ──
        titulo_el = page.query_selector("h2.title a, div.title h2 a, h2 a")
        titulo = titulo_el.inner_text().strip() if titulo_el else filme_api.get("title", "")

        # ── Sinopse ──
        sinopse_el = page.query_selector("div.overview p, p.overview")
        sinopse = sinopse_el.inner_text().strip() if sinopse_el else filme_api.get("overview", "")
        if len(sinopse) > 300:
            sinopse = sinopse[:297] + "..."

        # ── Ano — usa diretamente o dado da API que é confiável ──
        data_str = filme_api.get("release_date", "")
        ano = data_str[:4] if data_str else "N/A"

        # ── Nacionalidade via API de detalhes com tradução ──
        nacionalidade = "N/A"
        try:
            resp = requests.get(
                f"{TMDB_API_URL}/movie/{filme_id}",
                params={"api_key": TMDB_API_KEY, "language": "pt-BR"},
                timeout=10,
            )
            detalhes_api = resp.json()
            paises = detalhes_api.get("production_countries", [])
            if paises:
                nacionalidade = ", ".join([PAISES_PT.get(p["name"], p["name"]) for p in paises[:2]])
        except Exception:
            pass

        # ── Onde assistir via API de providers ──
        streaming = []
        try:
            resp = requests.get(
                f"{TMDB_API_URL}/movie/{filme_id}/watch/providers",
                params={"api_key": TMDB_API_KEY},
                timeout=10,
            )
            providers_data = resp.json()
            br_providers = providers_data.get("results", {}).get("BR", {})
            flatrate = br_providers.get("flatrate", [])
            streaming = [p["provider_name"] for p in flatrate[:4]]
        except Exception:
            pass

        # ── Poster ──
        poster = ""
        poster_path = filme_api.get("poster_path", "")
        if poster_path:
            poster = f"https://image.tmdb.org/t/p/w500{poster_path}"

        return {
            "id": filme_id,
            "titulo": titulo,
            "sinopse": sinopse,
            "ano": ano,
            "nacionalidade": nacionalidade,
            "streaming": streaming,
            "nota": round(filme_api.get("vote_average", 0.0), 1),
            "votos": filme_api.get("vote_count", 0),
            "url": url_filme,
            "poster": poster,
            "perfil": chave_perfil,
            "genero": perfil["genero_nome"],
            "descricao_perfil": perfil["descricao"],
        }

    except Exception as e:
        print(f"[scraper] Erro ao extrair detalhes de {url_filme}: {e}")
        return None


# ── Salvar ────────────────────────────────────────────────────────────────────

def salvar(dados: dict):
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    print(f"[scraper] Dados salvos em {DATA_PATH}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print(f"[scraper] Iniciando coleta — {datetime.now()}")

    if not TMDB_API_KEY:
        print("[scraper] TMDB_API_KEY não configurada no .env")
        return

    todos_filmes = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,  # headless=False para demonstração — True no Docker
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        page = browser.new_page()
        page.set_extra_http_headers({"Accept-Language": "pt-BR,pt;q=0.9"})

        for chave, perfil in PERFIS.items():
            print(f"\n[scraper] ── Perfil: {chave} ──")
            filmes_api = buscar_ids_por_perfil(perfil)

            if not filmes_api:
                todos_filmes[chave] = []
                continue

            filmes_detalhados = []
            # Limita a 10 filmes por perfil para não demorar demais
            for filme_api in filmes_api[:10]:
                detalhes = extrair_detalhes(page, filme_api, perfil, chave)
                if detalhes:
                    filmes_detalhados.append(detalhes)
                time.sleep(2)

            # Filtra especiais de TV disfarçados de filme
            TITULOS_EXCLUIR = ["doctor who", "strictly come dancing"]
            filmes_detalhados = [
                f for f in filmes_detalhados
                if not any(ex in f["titulo"].lower() for ex in TITULOS_EXCLUIR)
            ]

            todos_filmes[chave] = filmes_detalhados
            print(f"[scraper] {len(filmes_detalhados)} filmes detalhados para '{chave}'")
            time.sleep(3)

        browser.close()

    payload = {
        "atualizado_em": datetime.now().isoformat(),
        "perfis": todos_filmes,
    }
    
    # Remove filmes duplicados entre perfis (mantém no primeiro perfil encontrado)
    ids_vistos = set()
    for chave in todos_filmes:
        unicos = []
        for filme in todos_filmes[chave]:
            if filme["id"] not in ids_vistos:
                ids_vistos.add(filme["id"])
                unicos.append(filme)
        todos_filmes[chave] = unicos
    print(f"[scraper] Deduplicação concluída — {len(ids_vistos)} filmes únicos no total")
    salvar(payload)
    print(f"\n[scraper] Coleta finalizada — {datetime.now()}")


if __name__ == "__main__":
    main()