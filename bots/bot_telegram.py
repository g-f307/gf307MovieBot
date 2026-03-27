import json
import logging
import os
import random
from pathlib import Path

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

from bot_curadoria import gerar_curadoria

load_dotenv()

TOKEN = os.getenv("TELEGRAM_TOKEN")
BASE_DIR = Path(__file__).resolve().parent.parent
CURADORIA_PATH = Path(os.getenv("CURADORIA_PATH", str(BASE_DIR / "data" / "curadoria.json")))

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Dicionários do Funil ──
GENEROS = {
    "acao": "💥 Ação",
    "comedia": "😂 Comédia",
    "drama": "🎭 Drama",
    "terror": "🎃 Terror",
    "scifi": "🚀 Sci-Fi",
    "romance": "❤️ Romance",
    "suspense": "🔪 Suspense"
}

EPOCAS = {
    "classico": "🎞️ Clássico (Antes de 2000)",
    "anos2000": "📼 Anos 2000 (2000-2019)",
    "lancamento": "🔥 Lançamento (2020+)",
    "qualquer": "🎲 Tanto faz"
}

ESTILOS = {
    "lado_b": "🔍 Lado B (Joia Escondida)",
    "aclamado": "⭐ Aclamado (Muito elogiado)"
}

FRASES_LOADING = [
    "🎥 Ajustando o projetor...",
    "🎞️ Desenterrando os arquivos dos festivais...",
    "🍿 Preparando a sessão de cinema...",
    "🎟️ Procurando uma verdadeira obra-prima..."
]

estado_usuarios = {}

# ── Helpers ──────────────────────────────────────────────────────────────────

def formatar_legenda_filme(filme: dict) -> str:
    duracao = filme.get('duracao', 0)
    duracao_str = f"{duracao} min" if duracao else "N/A"
    
    linhas = [
        f"🎬 *{filme['titulo']}* ({filme.get('ano', 'N/A')})",
        f"👤 Direção: *{filme.get('diretor', 'Desconhecido')}*",
        f"⏱️ Duração: {duracao_str}\n",
        f"⭐ Nota: {filme['nota']:.1f} | 🌍 Origem: {filme.get('nacionalidade', 'N/A')}",
        f"🎭 Gênero: {filme['genero']}",
    ]
    
    streaming = filme.get('streaming', [])
    if streaming:
        linhas.append(f"📺 Onde assistir: {', '.join(streaming)}")
        
    sinopse = filme.get('sinopse', '')
    if sinopse:
        linhas.append(f"\n📝 *Sinopse:* _{sinopse}_\n")
        
    linhas.append(f"🔗 [Ver no TMDB]({filme['url']})")
    return "\n".join(linhas)

def gerar_teclado(dicionario: dict, prefixo: str) -> InlineKeyboardMarkup:
    botoes = [[InlineKeyboardButton(label, callback_data=f"{prefixo}:{chave}")] for chave, label in dicionario.items()]
    return InlineKeyboardMarkup(botoes)

def teclado_pos_sugestao() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔄 Outra Obra-prima", callback_data="acao:outra"),
            InlineKeyboardButton("🏠 Menu Principal", callback_data="acao:menu"),
        ]
    ])

# ── Handlers ─────────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    await update.message.reply_text(
        f"Bem-vindo ao circuito alternativo, {user.first_name} 🎟️\n\n"
        f"Esqueça os blockbusters genéricos. Aqui só entram obras cult, filmes de festival e joias escondidas da sétima arte.\n\n"
        f"Use /sugestao para começarmos a nossa sessão.",
    )

async def ajuda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📋 *Comandos da Bilheteria:*\n\n"
        "/sugestao — Iniciar o funil de curadoria\n"
        "/ultimo — Relembrar a última sessão\n"
        "/ajuda — Exibir este menu",
        parse_mode="Markdown",
    )

async def sugestao(update: Update, context: ContextTypes.DEFAULT_TYPE):
    estado_usuarios[update.effective_user.id] = {}
    await update.message.reply_text(
        "🎬 Passo 1: Qual gênero você quer explorar hoje?",
        reply_markup=gerar_teclado(GENEROS, "gen")
    )

async def enviar_filme(chat_id: int, filme: dict, context: ContextTypes.DEFAULT_TYPE):
    legenda = formatar_legenda_filme(filme)
    if filme.get("poster"):
        await context.bot.send_photo(chat_id=chat_id, photo=filme["poster"], caption=legenda, parse_mode="Markdown", reply_markup=teclado_pos_sugestao())
    else:
        await context.bot.send_message(chat_id=chat_id, text=legenda, parse_mode="Markdown", disable_web_page_preview=False, reply_markup=teclado_pos_sugestao())

async def ultimo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not CURADORIA_PATH.exists():
        await update.message.reply_text("O projetor ainda está desligado. Use /sugestao.")
        return
    with open(CURADORIA_PATH, "r", encoding="utf-8") as f:
        dados = json.load(f)
    filme = dados.get("ultimo_filme")
    if not filme:
        await update.message.reply_text("O projetor ainda está desligado. Use /sugestao.")
        return
    await enviar_filme(update.effective_chat.id, filme, context)

async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    data = query.data
    chat_id = update.effective_chat.id

    if user_id not in estado_usuarios:
        estado_usuarios[user_id] = {}

    if data.startswith("gen:"):
        estado_usuarios[user_id]["genero"] = data.split(":")[1]
        await query.edit_message_text("⏳ Passo 2: Qual é a sua preferência de época?", reply_markup=gerar_teclado(EPOCAS, "epo"))

    elif data.startswith("epo:"):
        estado_usuarios[user_id]["epoca"] = data.split(":")[1]
        await query.edit_message_text("🤌 Passo 3: Você prefere uma joia obscura ou um grande sucesso de crítica?", reply_markup=gerar_teclado(ESTILOS, "est"))

    elif data.startswith("est:"):
        estilo = data.split(":")[1]
        estado = estado_usuarios.get(user_id, {})
        
        await query.edit_message_text(random.choice(FRASES_LOADING))
        
        filme = gerar_curadoria(genero=estado.get("genero"), epoca=estado.get("epoca"), estilo=estilo)

        if not filme:
            await query.edit_message_text("Não encontrei nada tão específico no nosso catálogo agora. Tente relaxar alguns filtros na próxima /sugestao!")
            return

        await query.edit_message_text("🍿 Aqui está a seleção para você:")
        await enviar_filme(chat_id, filme, context)
        estado_usuarios.pop(user_id, None)

    elif data.startswith("acao:"):
        if data.split(":")[1] == "outra":
            estado_usuarios[user_id] = {}
            await context.bot.send_message(chat_id=chat_id, text="🎬 Que gênero vamos explorar agora?", reply_markup=gerar_teclado(GENEROS, "gen"))
        else:
            await context.bot.send_message(chat_id=chat_id, text="Use /sugestao para abrir a bilheteria novamente.")

def main():
    logger.info("Iniciando bot_telegram...")
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("ajuda", ajuda))
    app.add_handler(CommandHandler("sugestao", sugestao))
    app.add_handler(CommandHandler("ultimo", ultimo))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()