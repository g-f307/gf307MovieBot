import json
import os
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

load_dotenv()

TMDB_BASE_URL = "https://www.themoviedb.org"
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = Path(os.getenv("DATA_PATH", str(BASE_DIR / "data" / "filmes.json")))

PERFIS = {
    "terror_underground": {
        "genero_id": "27",
        "genero_nome": "Terror",
        "nota_minima": "7",
        "votos_minimos": 200,
        "votos_maximos": 5000,
        "descricao": "Terror pouco conhecido, bem avaliado pela crítica",
    },
    "drama_europeu": {
        "genero_id": "18",
        "genero_nome": "Drama",
        "nota_minima": "7",
        "votos_minimos": 100,
        "votos_maximos": 3000,
        "descricao": "Drama europeu cult e pouco famoso",
    },
    "scifi_cult": {
        "genero_id": "878",
        "genero_nome": "Ficção Científica",
        "nota_minima": "7",
        "votos_minimos": 150,
        "votos_maximos": 4000,
        "descricao": "Sci-fi cult e pouco mainstream",
    },
    "comedia_indie": {
        "genero_id": "35",
        "genero_nome": "Comédia",
        "nota_minima": "7",
        "votos_minimos": 100,
        "votos_maximos": 3000,
        "descricao": "Comédia independente e pouco conhecida",
    },
}


def montar_url(perfil: dict) -> str:
    return (
        f"{TMDB_BASE_URL}/discover/movie"
        f"?with_genres={perfil['genero_id']}"
        f"&vote_average.gte={perfil['nota_minima']}"
        f"&sort_by=vote_average.desc"
        f"&language=pt-BR"
    )


def extrair_filmes(page, perfil: dict, chave_perfil: str) -> list:
    url = montar_url(perfil)
    print(f"[scraper] Acessando: {url}")
    page.goto(url, wait_until="networkidle", timeout=60000)
    time.sleep(3)

    # Aguarda os cards carregarem
    page.wait_for_selector("div.card", timeout=15000)

    cards = page.query_selector_all("div.card")
    print(f"[scraper] Cards encontrados: {len(cards)}")
    filmes = []

    for card in cards:
        try:
            # Seletores atualizados para o layout atual do TMDB
            titulo_el = (
                card.query_selector("h2 a") or
                card.query_selector("p.title a") or
                card.query_selector("a.title") or
                card.query_selector("p a")
            )
            nota_el = (
                card.query_selector("div.user_score_chart") or
                card.query_selector("span.percentage") or
                card.query_selector(".consensus")
            )
            link_el = card.query_selector("a[href*='/movie/']")
            img_el = card.query_selector("img")

            titulo = titulo_el.inner_text().strip() if titulo_el else None
            if not titulo:
                continue

            # Nota via atributo data-percent (mais confiável no TMDB)
            nota = 0.0
            if nota_el:
                data_percent = nota_el.get_attribute("data-percent")
                if data_percent:
                    nota = float(data_percent) / 10
                else:
                    texto = nota_el.inner_text().strip().replace("%", "").replace(",", ".")
                    try:
                        val = float(texto)
                        nota = val / 10 if val > 10 else val
                    except ValueError:
                        nota = 0.0

            href = link_el.get_attribute("href") if link_el else ""
            url_filme = f"{TMDB_BASE_URL}{href}" if href else ""
            poster = img_el.get_attribute("src") if img_el else ""

            # Sem dado de votos via scraping — usa nota como filtro principal
            filmes.append({
                "titulo": titulo,
                "nota": nota,
                "votos": 0,
                "url": url_filme,
                "poster": poster,
                "perfil": chave_perfil,
                "genero": perfil["genero_nome"],
                "descricao_perfil": perfil["descricao"],
            })

        except Exception as e:
            print(f"[scraper] Erro ao extrair card: {e}")
            continue

    # Aplica filtro de nota mínima
    filmes = [f for f in filmes if f["nota"] >= float(perfil["nota_minima"])]
    print(f"[scraper] {len(filmes)} filmes extraídos para perfil '{chave_perfil}'")
    return filmes


def salvar(dados: dict):
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    print(f"[scraper] Dados salvos em {DATA_PATH}")


def main():
    print(f"[scraper] Iniciando coleta — {datetime.now()}")
    todos_filmes = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        page = browser.new_page()
        page.set_extra_http_headers({"Accept-Language": "pt-BR,pt;q=0.9"})

        for chave, perfil in PERFIS.items():
            try:
                filmes = extrair_filmes(page, perfil, chave)
                todos_filmes[chave] = filmes
                time.sleep(3)  # Respeita o servidor entre requisições
            except Exception as e:
                print(f"[scraper] Erro no perfil '{chave}': {e}")
                todos_filmes[chave] = []

        browser.close()

    payload = {
        "atualizado_em": datetime.now().isoformat(),
        "perfis": todos_filmes,
    }

    salvar(payload)
    print(f"[scraper] Coleta finalizada — {datetime.now()}")


if __name__ == "__main__":
    main()