import json
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

from bot_curadoria import gerar_curadoria

load_dotenv()

TOKEN = os.getenv("TELEGRAM_TOKEN")
BASE_DIR = Path(__file__).resolve().parent.parent
CURADORIA_PATH = Path(os.getenv("CURADORIA_PATH", str(BASE_DIR / "data" / "curadoria.json")))

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

PERFIS_LABELS = {
    "terror_underground": "🎃 Terror underground",
    "drama_europeu": "🎭 Drama europeu",
    "scifi_cult": "🚀 Sci-fi cult",
    "comedia_indie": "😄 Comédia indie",
}

POPULARIDADE_LABELS = {
    "nicho": "🔍 Pouco conhecido",
    "famoso": "⭐ Mais famoso",
}

# Armazena estado temporário das enquetes por usuário
estado_usuarios = {}


# ── Helpers ──────────────────────────────────────────────────────────────────

def formatar_legenda_filme(filme: dict) -> str:
    linhas = [
        f"🎬 *{filme['titulo']}* ({filme.get('ano', 'N/A')})",
        f"⭐ Nota: {filme['nota']:.1f} | 🗳 Votos: {filme['votos']}",
        f"🌍 Origem: {filme.get('nacionalidade', 'N/A')}",
        f"🎭 Gênero: {filme['genero']}",
    ]
    
    streaming = filme.get('streaming', [])
    if streaming:
        linhas.append(f"📺 Onde assistir: {', '.join(streaming)}")
        
    linhas.append(f"\n📌 _{filme['descricao_perfil']}_\n")
    
    sinopse = filme.get('sinopse', '')
    if sinopse:
        linhas.append(f"📝 *Sinopse:* {sinopse}\n")
        
    linhas.append(f"🔗 [Ver no TMDB]({filme['url']})")
    
    return "\n".join(linhas)


def teclado_perfis() -> InlineKeyboardMarkup:
    botoes = [
        [InlineKeyboardButton(label, callback_data=f"perfil:{chave}")]
        for chave, label in PERFIS_LABELS.items()
    ]
    botoes.append([InlineKeyboardButton("🎲 Surpreenda-me", callback_data="perfil:aleatorio")])
    return InlineKeyboardMarkup(botoes)


def teclado_popularidade() -> InlineKeyboardMarkup:
    botoes = [
        [InlineKeyboardButton(label, callback_data=f"pop:{chave}")]
        for chave, label in POPULARIDADE_LABELS.items()
    ]
    return InlineKeyboardMarkup(botoes)


def teclado_pos_sugestao() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔄 Outra sugestão", callback_data="acao:outra"),
            InlineKeyboardButton("🏠 Menu", callback_data="acao:menu"),
        ]
    ])


# ── Handlers ─────────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    await update.message.reply_text(
        f"Olá, {user.first_name}! 🎬\n\n"
        f"Eu sugiro filmes de nicho — pouco conhecidos, mas bem avaliados pela crítica.\n\n"
        f"Use /sugestao para começar ou /ajuda para ver os comandos.",
    )


async def ajuda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📋 *Comandos disponíveis:*\n\n"
        "/sugestao — receba uma sugestão de filme\n"
        "/ultimo — veja o último filme sugerido\n"
        "/ajuda — exibe esta mensagem",
        parse_mode="Markdown",
    )


async def sugestao(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Qual gênero você prefere hoje?",
        reply_markup=teclado_perfis(),
    )


async def enviar_filme(chat_id: int, filme: dict, context: ContextTypes.DEFAULT_TYPE):
    """Helper para enviar o filme com poster (se existir) e legenda formatada."""
    legenda = formatar_legenda_filme(filme)
    
    if filme.get("poster"):
        await context.bot.send_photo(
            chat_id=chat_id,
            photo=filme["poster"],
            caption=legenda,
            parse_mode="Markdown",
            reply_markup=teclado_pos_sugestao()
        )
    else:
        await context.bot.send_message(
            chat_id=chat_id,
            text=legenda,
            parse_mode="Markdown",
            disable_web_page_preview=False,
            reply_markup=teclado_pos_sugestao()
        )


async def ultimo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not CURADORIA_PATH.exists():
        await update.message.reply_text("Nenhuma sugestão gerada ainda. Use /sugestao.")
        return

    with open(CURADORIA_PATH, "r", encoding="utf-8") as f:
        dados = json.load(f)

    filme = dados.get("ultimo_filme")
    if not filme:
        await update.message.reply_text("Nenhuma sugestão gerada ainda. Use /sugestao.")
        return

    await enviar_filme(update.effective_chat.id, filme, context)


async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    data = query.data
    chat_id = update.effective_chat.id

    # ── Seleção de perfil ──
    if data.startswith("perfil:"):
        perfil = data.split(":")[1]
        estado_usuarios[user_id] = {"perfil": perfil}

        await query.edit_message_text(
            "Como você prefere o filme?",
            reply_markup=teclado_popularidade(),
        )

    # ── Seleção de popularidade ──
    elif data.startswith("pop:"):
        popularidade = data.split(":")[1]
        estado = estado_usuarios.get(user_id, {})
        perfil = estado.get("perfil", "aleatorio")

        # Altera a mensagem do menu em vez de sobrescrevê-la com o filme
        await query.edit_message_text("🔎 Buscando a sugestão perfeita...")

        # Ajusta perfil com base na popularidade
        perfil_final = None if perfil == "aleatorio" else perfil

        filme = gerar_curadoria(perfil_solicitado=perfil_final)

        if not filme:
            await query.edit_message_text(
                "Não encontrei filmes disponíveis no momento. "
                "Tente novamente mais tarde ou rode o scraper."
            )
            return

        # Filtra por popularidade: nicho = menos votos, famoso = mais votos
        if popularidade == "famoso":
            filme["descricao_perfil"] = "Mais conhecido dentro do nicho"

        # Edita a mensagem de loading para um texto final
        await query.edit_message_text("🍿 Aqui está sua sugestão:")

        # Envia o filme numa nova mensagem (com foto se possível)
        await enviar_filme(chat_id, filme, context)

        # Limpa estado do usuário
        estado_usuarios.pop(user_id, None)

    # ── Ações pós-sugestão ──
    elif data.startswith("acao:"):
        acao = data.split(":")[1]

        if acao == "outra":
            # Em vez de editar o poster antigo, enviamos uma nova mensagem de menu
            await context.bot.send_message(
                chat_id=chat_id,
                text="Qual gênero você prefere agora?",
                reply_markup=teclado_perfis(),
            )
        elif acao == "menu":
            await context.bot.send_message(
                chat_id=chat_id,
                text="Use /sugestao para uma nova sugestão ou /ajuda para ver os comandos."
            )


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    logger.info("Iniciando bot_telegram...")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("ajuda", ajuda))
    app.add_handler(CommandHandler("sugestao", sugestao))
    app.add_handler(CommandHandler("ultimo", ultimo))
    app.add_handler(CallbackQueryHandler(callback_handler))

    logger.info("Bot rodando em modo polling...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()