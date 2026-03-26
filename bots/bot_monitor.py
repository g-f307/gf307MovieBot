import json
import logging
import os
from datetime import datetime
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

# Uniformizado para funcionar bem tanto localmente quanto no Docker
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = Path(os.getenv("DATA_PATH", str(BASE_DIR / "data" / "filmes.json")))
MONITOR_PATH = Path(os.getenv("MONITOR_PATH", str(BASE_DIR / "data" / "monitor.json")))

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


# ── Helpers ───────────────────────────────────────────────────────────────────

def enviar_mensagem(texto: str):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": texto,
        "parse_mode": "Markdown",
        "disable_web_page_preview": True,
    }
    try:
        response = requests.post(url, json=payload, timeout=10)
        response.raise_for_status()
        logger.info("Mensagem enviada com sucesso.")
    except requests.RequestException as e:
        logger.error(f"Erro ao enviar mensagem: {e}")


def carregar_filmes() -> dict:
    if not DATA_PATH.exists():
        return {}
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def carregar_estado_monitor() -> dict:
    if not MONITOR_PATH.exists():
        return {"snapshot": {}, "ultima_verificacao": None}
    with open(MONITOR_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def salvar_estado_monitor(estado: dict):
    with open(MONITOR_PATH, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=2)


def gerar_snapshot(dados: dict) -> dict:
    snapshot = {}
    for perfil, filmes in dados.get("perfis", {}).items():
        snapshot[perfil] = [f["url"] for f in filmes]
    return snapshot


# ── Lógica de monitoramento ───────────────────────────────────────────────────

def detectar_novidades(snapshot_anterior: dict, snapshot_atual: dict) -> dict:
    novidades = {}

    for perfil, urls_atuais in snapshot_atual.items():
        urls_anteriores = set(snapshot_anterior.get(perfil, []))
        novas_urls = [url for url in urls_atuais if url not in urls_anteriores]
        novidades[perfil] = novas_urls

    return novidades


def montar_alerta(novidades: dict, dados_atuais: dict) -> str | None:
    linhas = ["🔔 *Novidades detectadas no TMDB!*\n"]
    total = 0

    filmes_por_url = {}
    for perfil, filmes in dados_atuais.get("perfis", {}).items():
        for filme in filmes:
            filmes_por_url[filme["url"]] = filme

    for perfil, urls_novas in novidades.items():
        if not urls_novas:
            continue

        linhas.append(f"*{perfil.replace('_', ' ').title()}*")

        for url in urls_novas[:3]:  # Máximo 3 por perfil para não estourar o limite
            filme = filmes_por_url.get(url)
            if filme:
                # Agora o alerta inclui o ano recém-adicionado
                ano = filme.get('ano', 'N/A')
                linhas.append(
                    f"• {filme['titulo']} ({ano}) — ⭐ {filme['nota']:.1f} ({filme['votos']} votos)"
                )
                total += 1

        linhas.append("")

    if total == 0:
        return None

    linhas.append(f"_Verificado em {datetime.now().strftime('%d/%m/%Y %H:%M')}_")
    return "\n".join(linhas)


def verificar_saude() -> str | None:
    if not DATA_PATH.exists():
        return (
            "⚠️ *Alerta de saúde do bot*\n\n"
            "O arquivo `filmes.json` não foi encontrado.\n"
            "O scraper pode não ter rodado corretamente."
        )

    dados = carregar_filmes()
    atualizado_em = dados.get("atualizado_em")

    if not atualizado_em:
        return None

    ultima = datetime.fromisoformat(atualizado_em)
    horas_desde_update = (datetime.now() - ultima).total_seconds() / 3600

    if horas_desde_update > 25:
        return (
            f"⚠️ *Alerta de saúde do bot*\n\n"
            f"Os dados do TMDB não são atualizados há "
            f"{int(horas_desde_update)} horas.\n"
            f"Verifique se o scraper está rodando corretamente."
        )

    return None


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    logger.info(f"[monitor] Iniciando verificação — {datetime.now()}")

    if not TOKEN or not CHAT_ID:
        logger.error("[monitor] TELEGRAM_TOKEN ou TELEGRAM_CHAT_ID não configurados.")
        return

    # Verifica saúde geral do sistema
    alerta_saude = verificar_saude()
    if alerta_saude:
        enviar_mensagem(alerta_saude)

    dados_atuais = carregar_filmes()
    if not dados_atuais:
        logger.warning("[monitor] Nenhum dado disponível para monitorar.")
        return

    estado = carregar_estado_monitor()
    snapshot_anterior = estado.get("snapshot", {})
    snapshot_atual = gerar_snapshot(dados_atuais)

    # Primeira execução — só salva o snapshot sem alertar
    if not snapshot_anterior:
        logger.info("[monitor] Primeira execução. Salvando snapshot inicial.")
        estado["snapshot"] = snapshot_atual
        estado["ultima_verificacao"] = datetime.now().isoformat()
        salvar_estado_monitor(estado)
        return

    novidades = detectar_novidades(snapshot_anterior, snapshot_atual)
    alerta = montar_alerta(novidades, dados_atuais)

    if alerta:
        enviar_mensagem(alerta)
        logger.info("[monitor] Alerta de novidades enviado.")
    else:
        logger.info("[monitor] Nenhuma novidade detectada.")

    # Atualiza snapshot
    estado["snapshot"] = snapshot_atual
    estado["ultima_verificacao"] = datetime.now().isoformat()
    salvar_estado_monitor(estado)

    logger.info(f"[monitor] Verificação concluída — {datetime.now()}")


if __name__ == "__main__":
    main()