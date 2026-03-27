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

# Perfis simplificados e com mais gêneros
PERFIS = {
    "acao": {"genero_id": 28, "genero_nome": "Ação"},
    "comedia": {"genero_id": 35, "genero_nome": "Comédia"},
    "drama": {"genero_id": 18, "genero_nome": "Drama"},
    "terror": {"genero_id": 27, "genero_nome": "Terror"},
    "scifi": {"genero_id": 878, "genero_nome": "Ficção Científica"},
    "romance": {"genero_id": 10749, "genero_nome": "Romance"},
    "suspense": {"genero_id": 53, "genero_nome": "Suspense"},
}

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

# ── API REST: busca IDs filtrados ─────────────────────────────────────────────

def buscar_ids_por_perfil(perfil: dict) -> list:
    params = {
        "api_key": TMDB_API_KEY,
        "language": "pt-BR",
        "with_genres": perfil["genero_id"],
        # Régua de qualidade padrão para todos os gêneros:
        "vote_average.gte": 7.2,
        "vote_count.gte": 800,
        "vote_count.lte": 7000,
        "sort_by": "vote_average.desc",
        "without_genres": "16,10751,10770",  # Exclui animação, família e filmes de TV
        "with_original_language": "en|pt|fr|de|it|es|ja|ko",
        "with_runtime.gte": 90, # Apenas longas-metragens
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
        print(f"[scraper] API retornou {len(filmes)} filmes para {perfil['genero_nome']}")
        return filmes
    except requests.RequestException as e:
        print(f"[scraper] Erro na API REST: {e}")
        return []


# ── Playwright: extrai detalhes de cada filme ─────────────────────────────────

def extrair_detalhes(page, filme_api: dict, chave_perfil: str, nome_genero: str) -> dict | None:
    filme_id = filme_api.get("id")
    url_filme = f"{TMDB_BASE_URL}/movie/{filme_id}"

    try:
        print(f"[scraper] Playwright acessando: {url_filme}")
        page.goto(url_filme, wait_until="networkidle", timeout=60000)
        time.sleep(2)

        titulo_el = page.query_selector("h2.title a, div.title h2 a, h2 a")
        titulo = titulo_el.inner_text().strip() if titulo_el else filme_api.get("title", "")

        sinopse_el = page.query_selector("div.overview p, p.overview")
        sinopse = sinopse_el.inner_text().strip() if sinopse_el else filme_api.get("overview", "")
        if len(sinopse) > 700:
            sinopse = sinopse[:697] + "..."

        data_str = filme_api.get("release_date", "")
        ano = data_str[:4] if data_str else "N/A"

        # ── Nacionalidade, Diretor e Duração via API de detalhes ──
        nacionalidade = "N/A"
        diretor = "Desconhecido"
        duracao = 0
        try:
            # Usando append_to_response para pegar equipe técnica (credits) numa requisição só
            resp = requests.get(
                f"{TMDB_API_URL}/movie/{filme_id}",
                params={"api_key": TMDB_API_KEY, "language": "pt-BR", "append_to_response": "credits"},
                timeout=10,
            )
            detalhes_api = resp.json()
            
            paises = detalhes_api.get("production_countries", [])
            if paises:
                nacionalidade = ", ".join([PAISES_PT.get(p["name"], p["name"]) for p in paises[:2]])
                
            equipe = detalhes_api.get("credits", {}).get("crew", [])
            diretor = next((c["name"] for c in equipe if c["job"] == "Director"), "Desconhecido")
            
            duracao = detalhes_api.get("runtime", 0)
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

        poster = ""
        poster_path = filme_api.get("poster_path", "")
        if poster_path:
            poster = f"https://image.tmdb.org/t/p/w500{poster_path}"

        return {
            "id": filme_id,
            "titulo": titulo,
            "sinopse": sinopse,
            "ano": ano,
            "duracao": duracao,
            "diretor": diretor,
            "nacionalidade": nacionalidade,
            "streaming": streaming,
            "nota": round(filme_api.get("vote_average", 0.0), 1),
            "votos": filme_api.get("vote_count", 0),
            "url": url_filme,
            "poster": poster,
            "perfil": chave_perfil,
            "genero": nome_genero,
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
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        page = browser.new_page()
        page.set_extra_http_headers({"Accept-Language": "pt-BR,pt;q=0.9"})

        for chave, perfil in PERFIS.items():
            print(f"\n[scraper] ── Gênero: {perfil['genero_nome']} ──")
            filmes_api = buscar_ids_por_perfil(perfil)

            if not filmes_api:
                todos_filmes[chave] = []
                continue

            filmes_detalhados = []
            # Aumentei para 15 filmes por gênero para termos mais opções nos filtros do bot!
            for filme_api in filmes_api[:15]:
                detalhes = extrair_detalhes(page, filme_api, chave, perfil["genero_nome"])
                if detalhes:
                    filmes_detalhados.append(detalhes)
                time.sleep(2)

            todos_filmes[chave] = filmes_detalhados
            print(f"[scraper] {len(filmes_detalhados)} filmes detalhados para '{chave}'")
            time.sleep(3)

        browser.close()

    payload = {
        "atualizado_em": datetime.now().isoformat(),
        "perfis": todos_filmes,
    }
    
    # Deduplicação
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