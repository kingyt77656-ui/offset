import re
import logging
import io
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

# ============================================================
# CONFIGURATION
# ============================================================
BOT_TOKEN = "8539113158:AAHFnTR3sZCSCtQv_f-iNzxPPSq-fygvAf0"

# Default fixed bytes pattern (your preferred one)
DEFAULT_BYTE_PLACEHOLDER = "00 00 80 D2 C0 03 5F D6"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def clean_bytes(raw: str) -> str:
    """Normalize spacing (keep original hex case if present)."""
    return " ".join(raw.split())


def find_bytes_for_offset(text: str, offset_span: tuple) -> str:
    """
    Try to find a hex-byte sequence (pairs) near the offset.
    Prefer same line; fallback to a small window; else default.
    """
    start, end = offset_span
    # find start of line and end of line
    line_start = text.rfind("\n", 0, start)
    line_start = 0 if line_start == -1 else line_start + 1
    line_end = text.find("\n", end)
    line_end = len(text) if line_end == -1 else line_end
    line = text[line_start:line_end]

    # look for byte sequences (pairs)
    m = re.search(r'([0-9A-Fa-f]{2}(?:\s+[0-9A-Fa-f]{2}){3,})', line)
    if m:
        return clean_bytes(m.group(1))

    # try nearby area (before & after)
    window_start = max(0, start - 120)
    window_end = min(len(text), end + 120)
    window = text[window_start:window_end]
    m2 = re.search(r'([0-9A-Fa-f]{2}(?:\s+[0-9A-Fa-f]{2}){3,})', window)
    if m2:
        return clean_bytes(m2.group(1))

    # default fallback
    return DEFAULT_BYTE_PLACEHOLDER


def build_mempatch(libname: str, offset: str, bytes_seq: str) -> str:
    return f'MemoryPatch::createWithHex("{libname}",{offset},"{bytes_seq}").Modify();'


def build_patchlib(libname: str, offset: str, bytes_seq: str) -> str:
    return f'PATCH_LIB("{libname}","{offset}","{bytes_seq}");'


# ============================================================
# MESSAGE HANDLER
# (Fully automatic: detect lib if present, auto BOTH formats, send txt file)
# ============================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    guidance_text = (
        "👋 **Welcome to Pro Gamer Offset Bot!**\n\n"
        "This bot is fully automatic. Here's how to use it:\n\n"
        "🧩 **Step-by-step guide:**\n"
        "1️⃣ Send or paste your disassembly or code snippet containing offsets (lines like `0x0003d5a4 ...`).\n"
        "2️⃣ The bot will automatically:\n"
        "   - Detect your library name (like `libexample.so`).\n"
        "   - Extract all unique offsets (starting with 0x).\n"
        "   - Try to locate nearby hex byte sequences for each offset.\n"
        "   - Generate **both patch formats automatically**:\n"
        "        🔹 MemoryPatch format\n"
        "        🔹 PATCH_LIB format\n"
        "   - Combine everything into a .txt file named:\n"
        "        `made by pro gamer offset bot.txt`\n"
        "3️⃣ You'll get the file directly here in chat.\n\n"
        "💡 **Example usage:**\n"
        "Just send lines like:\n\n"
        "`0x0003d5a4      00c847f9       ldr x0, [x0, 0xf90]`\n"
        "`0x0003d5a8      410f00f0       adrp x1, section..data`\n\n"
        "The bot will generate automatically:\n\n"
        "`MemoryPatch::createWithHex(\"libyourlibname.so\",0x0003d5a4,\"00 C8 47 F9\").Modify();`\n"
        "`PATCH_LIB(\"libyourlibname.so\",\"0x0003d5a4\",\"00 C8 47 F9\");`\n\n"
        "🚀 **That’s it!** No manual selection, no commands, just paste and get your results!\n"
        "\n✨ Developed by Pro Gamer Offset Bot ✨"
    )

    await update.message.reply_text(guidance_text, parse_mode="Markdown")


async def extract_offsets(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text or ""
    # auto-detect library like libsomething.so (first match)
    lib_match = re.search(r"\b(lib[\w\-\.]+\.so)\b", text, flags=re.IGNORECASE)
    libname = lib_match.group(1) if lib_match else "libyourlibname.so"

    matches = list(re.finditer(r'0x[0-9A-Fa-f]+', text))
    if not matches:
        await update.message.reply_text("⚠️ No hexadecimal offsets found in the message.")
        return

    seen = set()
    offsets_info = []
    for m in matches:
        off = m.group(0).lower()
        if off not in seen:
            seen.add(off)
            bytes_seq = find_bytes_for_offset(text, m.span())
            offsets_info.append((off, bytes_seq))

    # Build output (both formats automatically)
    lines = []
    lines.append(f"Library: {libname}")
    lines.append("Output formats: MemoryPatch (1) and PATCH_LIB (2)")
    lines.append("")

    for off, bytes_seq in offsets_info:
        lines.append(build_mempatch(libname, off, bytes_seq))
        lines.append(build_patchlib(libname, off, bytes_seq))
        lines.append("")

    result = "\n".join(lines).strip()

    # prepare file and send as document
    filename = "made by pro gamer offset bot.txt"
    bio = io.BytesIO(result.encode("utf-8"))
    bio.name = filename
    bio.seek(0)

    # send a short summary first
    summary = (
        f"✅ Found {len(offsets_info)} unique offsets.\n"
        f"📚 Library used: {libname}\n"
        f"📄 Sending output file: {filename}"
    )
    await update.message.reply_text(summary)
    await update.message.reply_document(document=bio, filename=filename)


# ============================================================
# MAIN ENTRY
# ============================================================

def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    # Keep only start and automatic extractor (no manual options)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, extract_offsets))

    print("✅ Offset Patch Bot (automatic) with full guidance is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
