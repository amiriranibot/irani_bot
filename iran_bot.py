# -*- coding: utf-8 -*-
"""
ربات بازی «ایران» — یک اقتصاد/بازی متنی برای گروه‌های تلگرام
ساخته‌شده با python-telegram-bot نسخه ۲۰ (async) + SQLite

نصب:
    pip install python-telegram-bot==20.7

اجرا:
    1) پایین همین فایل مقدار BOT_TOKEN و OWNER_IDS را پر کنید.
    2) python iran_bot.py

نکته‌های مهم (فرض‌هایی که چون در متن درخواست دقیق مشخص نشده بود، من گذاشتم و
به‌راحتی می‌توانید در بخش CONFIG تغییرشان دهید):
    - قیمت خانه را طبق مثال‌های شما (لول×۱۰,۰۰۰ تومان) گذاشتم، هرچند خودتان
      برای لول ۵۰ عدد ۵ میلیون را هم گفتید که با این ضرب هم‌خوان نیست؛
      HOUSE_PRICE_PER_LEVEL را در CONFIG عوض کنید تا با نظرتان یکی شود.
    - درآمد شغل «برنامه‌نویس» را چون عددی نگفتید، ۱,۰۰۰,۰۰۰ تومان هر ۱۲ ساعت
      گذاشتم — در دیکشنری JOBS قابل تغییر است.
    - لیست تیم‌های فوتبال/بسکتبال/والیبال را نمونه گذاشتم؛ چون بدون اتصال
      اینترنت نمی‌توانم فهرست دقیق فصل جاری را تایید کنم، در دیکشنری
      ATHLETE_LEAGUES خودتان می‌توانید اسم تیم‌ها را ویرایش/به‌روزرسانی کنید.
    - کول‌داون شخصی دزدی از خانه/مغازه را ۱ ساعت گذاشتم (فقط برای بانک‌ها
      عدد دقیق گفته بودید).
    - بازی‌های دوز و سنگ‌کاغذ‌قیچی به‌صورت شرط‌بندی بین دو نفر پیاده شده‌اند.
"""

import os
import sqlite3
import random
import string
import uuid
import logging
from datetime import datetime, timedelta

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("iran_bot")

# ============================== CONFIG ==================================

# توکن و آیدی مالکین را ترجیحا از Environment Variables می‌خوانیم (برای Railway و امثالش)
# اگر متغیر محیطی ست نشده باشد، از همین مقدار پیش‌فرض زیر استفاده می‌شود (برای اجرای محلی/ترموکس).
BOT_TOKEN = os.environ.get("BOT_TOKEN", "PUT_YOUR_BOT_TOKEN_HERE")
_owner_ids_env = os.environ.get("OWNER_IDS", "")
if _owner_ids_env:
    OWNER_IDS = [int(x.strip()) for x in _owner_ids_env.split(",") if x.strip()]
else:
    OWNER_IDS = [111111111, 222222222]  # آیدی عددی دو مالک ربات را اینجا بگذارید
DB_PATH = "iran_bot.db"
CURRENCY = "تومان"

IRAN_TRIGGER = "ایران"
MENU_TRIGGER = "ایرانی"       # با نوشتن این کلمه پنل اصلی بالا می‌آید
HELP_TRIGGER = "راهنما"

IRAN_COOLDOWN_MIN = 5           # هر ۵ دقیقه یک‌بار می‌شود «ایران» گفت
IRAN_REWARD_MIN = 1000
IRAN_REWARD_MAX = 10000

MAX_LEVEL = 50
FIRST_LEVEL_REQ = 10            # برای لول ۱ باید ۱۰ بار ایران گفت
TARGET_TOTAL_AT_MAX = 8000      # جمع کل تا لول ۵۰ حدود ۸۰۰۰ بار

HOUSE_PRICE_PER_LEVEL = 10000    # هر لول خانه ۱۰,۰۰۰ تومان بیشتر از قبلی

CARS = {
    "pride":  {"name": "پراید",     "seats": 4, "price": 150000, "min_level": 3},
    "pars":   {"name": "پژو پارس",  "seats": 5, "price": 450000, "min_level": 3},
    "405":    {"name": "پژو ۴۰۵",   "seats": 5, "price": 450000, "min_level": 3},
    "zantia": {"name": "زانتیا",    "seats": 5, "price": 500000, "min_level": 3},
}
CAR_INCOME_BONUS = 100000  # پاداش ثابت به درآمد شغلی برای دارندگان ماشین

JOBS = {
    "azad": {
        "label": "🧑‍🔧 آزاد",
        "min_level": 2,
        "options": {
            "fruit": {"name": "میوه‌فروشی", "income": 500000, "hours": 12},
            "cafe": {"name": "کافه", "income": 640000, "hours": 12},
            "mechanic": {"name": "مکانیکی", "income": 1500000, "hours": 17},
        },
    },
    "programmer": {
        "label": "💻 برنامه‌نویس",
        "min_level": 2,
        "income": 1000000,  # فرض من — عددی در درخواست شما مشخص نشده بود
        "hours": 12,
    },
    "doctor": {
        "label": "🩺 دکتر",
        "min_level": 2,
        "income_before_lvl3": 0,
        "income": 2000000,
        "hours": 15,
        "active_from_level": 3,
    },
    "athlete": {
        "label": "🏅 ورزشکار",
        "min_level": 2,
    },
}

ATHLETE_LEAGUES = {
    "football": {
        "label": "⚽️ فوتبال (لیگ برتر ایران)",
        "hours": 15,
        "best_income": 3000000,
        "worst_income": 300000,
        "best_team": "پرسپولیس",
        "worst_team": "چادرملو",
        "teams": [
            "پرسپولیس", "استقلال", "سپاهان", "تراکتور", "الوند",
            "فولاد خوزستان", "گل‌گهر سیرجان", "ذوب‌آهن", "ملوان بندرانزلی",
            "آلومینیوم اراک", "هوادار", "خیبر خرم‌آباد", "مس رفسنجان",
            "استقلال خوزستان", "پیکان", "نساجی مازندران", "چادرملو",
        ],
    },
    "basketball": {
        "label": "🏀 بسکتبال (NBA)",
        "hours": 15,
        "best_income": 3000000,
        "worst_income": 300000,
        "best_team": "بوستون سلتیکس",
        "worst_team": "واشینگتن ویزاردز",
        "teams": [
            "بوستون سلتیکس", "دنور ناگتس", "میلواکی باکس", "فینیکس سانز",
            "لس‌آنجلس لیکرز", "گلدن استیت واریرز", "دالاس ماوریکس",
            "میامی هیت", "نیویورک نیکس", "شیکاگو بولز",
            "سن‌آنتونیو اسپرز", "شارلوت هورنتس", "دیترویت پیستونز",
            "پورتلند تریل‌بلیزرز", "واشینگتن ویزاردز",
        ],
    },
    "volleyball": {
        "label": "🏐 والیبال (لیگ برتر ایران)",
        "hours": 15,
        "best_income": 3000000,
        "worst_income": 300000,
        "best_team": "سایپا",
        "worst_team": "شهرداری ورامین",
        "teams": [
            "سایپا", "شهرداری ارومیه", "پیکان", "شهرداری گنبد",
            "سارویان مازندران", "متین ورامین", "گاز استان خراسان",
            "خاتم اردکان", "شهرداری ورامین",
        ],
    },
}

BANKS = {
    "sepah":   {"name": "بانک سپه",     "min": 1000000, "max": 8000000,  "hours": 2},
    "saderat": {"name": "بانک صادرات",  "min": 1000000, "max": 9000000,  "hours": 2},
    "melli":   {"name": "بانک ملی",     "min": 1000000, "max": 12000000, "hours": 3},
}
BANK_ARREST_CHANCE = 0.55

HOUSE_ROB_MIN, HOUSE_ROB_MAX, HOUSE_ARREST_CHANCE = 1000000, 4500000, 0.45
SHOP_ROB_MIN, SHOP_ROB_MAX, SHOP_ARREST_CHANCE = 1000000, 6500000, 0.52
PERSONAL_ROB_COOLDOWN_MIN = 60  # کول‌داون شخصی دزدی خانه/مغازه (فرض من)
JAIL_HOURS = 8

MARRIAGE_LEVELS = {1: 4, 2: 20, 3: 50}   # همسر شماره ← لول لازم
MARRIAGE_COOLDOWN_HOURS = 5
MARRIAGE_SUCCESS_CHANCE = 0.35
KIDS_MIN_LEVEL = 5
KIDS_PER_WIFE = 2
KIDS_MAX_TOTAL = 6

ATHLETE_TEAM_CHANGE_DAYS = 5

# ============================ سطح‌بندی (لول) ============================

def generate_level_requirements(max_level=MAX_LEVEL, first=FIRST_LEVEL_REQ,
                                 target_total=TARGET_TOTAL_AT_MAX):
    """تعداد دفعاتی که باید 'ایران' گفته شود تا هر لول رد شود.
    یک دنباله‌ی حسابی می‌سازیم که مجموعش تقریبا برابر target_total شود."""
    n = max_level
    d = (target_total - n * first) / (n * (n - 1) / 2)
    reqs = []
    for k in range(1, n + 1):
        reqs.append(max(1, round(first + (k - 1) * d)))
    return reqs

LEVEL_REQUIREMENTS = generate_level_requirements()  # index 0 -> لول ۱ لازم است


def req_for_next_level(current_level: int) -> int:
    if current_level >= MAX_LEVEL:
        return 0
    return LEVEL_REQUIREMENTS[current_level]


def house_price(level: int) -> int:
    return level * HOUSE_PRICE_PER_LEVEL


# ================================ DB ====================================

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db()
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        toman INTEGER DEFAULT 0,
        level INTEGER DEFAULT 0,
        progress_count INTEGER DEFAULT 0,
        last_iran_time TEXT,
        house_level INTEGER DEFAULT 0,
        job_type TEXT,
        job_sub TEXT,
        job_team TEXT,
        job_income INTEGER DEFAULT 0,
        job_hours INTEGER DEFAULT 0,
        last_job_collect TEXT,
        job_total_earned INTEGER DEFAULT 0,
        last_team_change TEXT,
        car_key TEXT,
        wives INTEGER DEFAULT 0,
        kids INTEGER DEFAULT 0,
        last_marriage_attempt TEXT,
        last_rob_house TEXT,
        last_rob_shop TEXT,
        rob_total_earned INTEGER DEFAULT 0,
        jailed_until TEXT,
        created_at TEXT
    )""")
    c.execute("""
    CREATE TABLE IF NOT EXISTS bank_pots (
        bank_key TEXT PRIMARY KEY,
        amount INTEGER,
        last_reset TEXT
    )""")
    for key, b in BANKS.items():
        c.execute("SELECT bank_key FROM bank_pots WHERE bank_key=?", (key,))
        if not c.fetchone():
            amount = random.randint(b["min"], b["max"])
            c.execute("INSERT INTO bank_pots (bank_key, amount, last_reset) VALUES (?,?,?)",
                       (key, amount, now_iso()))
    conn.commit()
    conn.close()


def now_iso():
    return datetime.utcnow().isoformat()


def parse_iso(s):
    if not s:
        return None
    return datetime.fromisoformat(s)


def get_user(user_id: int, username: str = None):
    conn = db()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    if row is None:
        c.execute("""INSERT INTO users (user_id, username, created_at)
                     VALUES (?,?,?)""", (user_id, username or "", now_iso()))
        conn.commit()
        c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone()
    elif username and row["username"] != username:
        c.execute("UPDATE users SET username=? WHERE user_id=?", (username, user_id))
        conn.commit()
    conn.close()
    return dict(row)


def update_user(user_id: int, **fields):
    if not fields:
        return
    conn = db()
    c = conn.cursor()
    keys = ", ".join(f"{k}=?" for k in fields)
    values = list(fields.values()) + [user_id]
    c.execute(f"UPDATE users SET {keys} WHERE user_id=?", values)
    conn.commit()
    conn.close()


def add_toman(user_id: int, amount: int):
    if user_id in OWNER_IDS and amount < 0:
        # موجودی مالکین عملا نامحدود است؛ کسر از آن‌ها را نادیده می‌گیریم
        return
    u = get_user(user_id)
    new_balance = max(0, u["toman"] + amount)
    update_user(user_id, toman=new_balance)


def fmt(n: int) -> str:
    return f"{n:,} {CURRENCY}"


def is_jailed(u: dict):
    j = parse_iso(u.get("jailed_until"))
    if j and j > datetime.utcnow():
        return True, j
    return False, None


def family_size(u: dict) -> int:
    return 1 + u["wives"] + u["kids"]


# ============================= لول‌آپ ====================================

def apply_iran_progress(u: dict) -> list:
    """پیشرفت شمارش 'ایران' را ثبت و در صورت لازم لول‌آپ می‌کند.
    خروجی: پیام‌های اطلاع‌رسانی لول‌آپ (اگر رخ داده باشد)."""
    messages = []
    level = u["level"]
    progress = u["progress_count"] + 1
    while level < MAX_LEVEL and progress >= req_for_next_level(level):
        progress -= req_for_next_level(level)
        level += 1
        messages.append(f"🎉 تبریک! به لول {level} رسیدی!" + unlock_text(level))
    update_user(u["user_id"], level=level, progress_count=progress)
    return messages


def unlock_text(level: int) -> str:
    unlocks = {
        1: "\n🏠 حالا می‌تونی خونه بخری.",
        2: "\n💼 حالا می‌تونی شغل انتخاب کنی و بازی‌های دوز/سنگ‌کاغذ‌قیچی رو باز کنی.",
        3: "\n🚗 حالا می‌تونی ماشین بخری. (شغل دکتر هم از این لول درآمد داره)",
        4: "\n💍 حالا می‌تونی همسر اول رو بگیری.",
        5: "\n👶 حالا می‌تونی بچه‌دار بشی.",
        6: "\n🦹 حالا پنل سرقت برات باز شد.",
        20: "\n💍 حالا می‌تونی همسر دوم رو بگیری.",
        50: "\n💍 حالا می‌تونی همسر سوم رو بگیری. لول مکس رسیدی!",
    }
    return unlocks.get(level, "")


# =========================== کیبوردهای شیشه‌ای ===========================

def main_menu_kb(u: dict) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton("🏠 خانه من", callback_data="house"),
             InlineKeyboardButton("📊 وضعیت من", callback_data="profile")]]
    if u["level"] >= 2:
        rows.append([InlineKeyboardButton("💼 شغل", callback_data="job"),
                     InlineKeyboardButton("🎮 بازی‌ها", callback_data="games")])
    if u["level"] >= 3:
        rows.append([InlineKeyboardButton("🚗 ماشین", callback_data="car")])
    if u["level"] >= 4:
        rows.append([InlineKeyboardButton("💍 ازدواج", callback_data="marriage")])
    if u["level"] >= KIDS_MIN_LEVEL:
        rows.append([InlineKeyboardButton("👶 بچه‌دار شدن", callback_data="kids")])
    if u["level"] >= 6:
        rows.append([InlineKeyboardButton("🦹 سرقت", callback_data="rob")])
    rows.append([InlineKeyboardButton("🏆 لیدربرد", callback_data="lb")])
    return InlineKeyboardMarkup(rows)


def back_kb(target="main"):
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازگشت", callback_data=target)]])


# =============================== هندلرها =================================

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = get_user(update.effective_user.id, update.effective_user.username)
    await update.message.reply_text(
        "به بازی «ایران» خوش اومدی! 🦁☀️\n"
        f"با نوشتن کلمه‌ی «{IRAN_TRIGGER}» هر {IRAN_COOLDOWN_MIN} دقیقه یک‌بار پول و امتیاز می‌گیری.\n"
        f"برای باز کردن پنل هر وقت خواستی بنویس «{MENU_TRIGGER}».",
        reply_markup=main_menu_kb(u),
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "📖 راهنمای بازی:\n\n"
        f"• نوشتن «{IRAN_TRIGGER}» هر {IRAN_COOLDOWN_MIN} دقیقه: پول تصادفی + امتیاز لول\n"
        f"• نوشتن «{MENU_TRIGGER}»: باز کردن پنل شیشه‌ای اصلی\n"
        "• لول ۱: خرید خانه\n"
        "• لول ۲: انتخاب شغل + بازی‌های دوز/سنگ‌کاغذ‌قیچی\n"
        "• لول ۳: خرید ماشین\n"
        "• لول ۴: ازدواج (همسر اول)\n"
        "• لول ۵: بچه‌دار شدن\n"
        "• لول ۶: پنل سرقت (بانک/خانه/مغازه)\n"
        "• لول ۲۰: همسر دوم\n"
        "• لول ۵۰: همسر سوم (لول مکس)\n\n"
        "برای بازی دوز یا سنگ‌کاغذ‌قیچی با شرط بندی بنویس:\n"
        "«دوز 5000» یا «شرط 5000» (برای سنگ‌کاغذ‌قیچی)\n"
    )
    await update.message.reply_text(text)


async def owner_admin_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """دستورهای مالکین: 'افزایش <مبلغ>' یا 'کاهش <مبلغ>' با ریپلای یا آیدی عددی."""
    msg = update.message
    if update.effective_user.id not in OWNER_IDS:
        return False
    parts = msg.text.strip().split()
    if len(parts) < 2 or parts[0] not in ("افزایش", "کاهش"):
        return False
    try:
        amount = int(parts[1])
    except ValueError:
        return False

    target_id = None
    if msg.reply_to_message:
        target_id = msg.reply_to_message.from_user.id
    elif len(parts) >= 3 and parts[2].isdigit():
        target_id = int(parts[2])

    if target_id is None:
        await msg.reply_text("باید روی پیام فرد ریپلای بزنی یا آیدی عددیش رو بنویسی.")
        return True

    get_user(target_id)
    if parts[0] == "افزایش":
        add_toman(target_id, amount)
        await msg.reply_text(f"✅ {fmt(amount)} به موجودی کاربر اضافه شد.")
    else:
        add_toman(target_id, -amount)
        await msg.reply_text(f"✅ {fmt(amount)} از موجودی کاربر کم شد.")
    return True


# --- بازی‌های شرط‌بندی (دوز / سنگ‌کاغذ‌قیچی) ---
PENDING_GAMES = {}   # game_id -> dict
ACTIVE_DOZ = {}       # game_id -> board state
ACTIVE_RPS = {}       # game_id -> choices


def new_game_id():
    return uuid.uuid4().hex[:8]


async def game_text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    text = msg.text.strip()
    parts = text.split()
    if len(parts) != 2 or not parts[1].isdigit():
        return False
    kind = None
    if parts[0] == "دوز":
        kind = "doz"
    elif parts[0] in ("شرط", "سنگکاغذقیچی"):
        kind = "rps"
    if kind is None:
        return False

    u = get_user(update.effective_user.id, update.effective_user.username)
    if u["level"] < 2:
        await msg.reply_text("بازی‌ها از لول ۲ باز می‌شن.")
        return True
    amount = int(parts[1])
    if u["toman"] < amount and update.effective_user.id not in OWNER_IDS:
        await msg.reply_text("موجودیت برای این شرط کافی نیست.")
        return True

    gid = new_game_id()
    PENDING_GAMES[gid] = {
        "kind": kind, "amount": amount,
        "p1": update.effective_user.id, "p1_name": update.effective_user.first_name,
    }
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ پیوستن به بازی", callback_data=f"join:{gid}")]])
    label = "دوز" if kind == "doz" else "سنگ‌کاغذ‌قیچی"
    await msg.reply_text(
        f"🎮 {update.effective_user.first_name} یک بازی {label} با شرط {fmt(amount)} باز کرد.\n"
        "کی می‌پیونده؟",
        reply_markup=kb,
    )
    return True


def check_doz_winner(board):
    lines = [(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]
    for a, b, c in lines:
        if board[a] and board[a] == board[b] == board[c]:
            return board[a]
    if all(board):
        return "draw"
    return None


def doz_board_kb(gid, board):
    symbols = {None: "▫️", "X": "❌", "O": "⭕️"}
    rows = []
    for r in range(3):
        row = []
        for cidx in range(3):
            i = r * 3 + cidx
            row.append(InlineKeyboardButton(symbols[board[i]], callback_data=f"doz:{gid}:{i}"))
        rows.append(row)
    return InlineKeyboardMarkup(rows)


async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    data = q.data
    uid = update.effective_user.id
    u = get_user(uid, update.effective_user.username)
    await q.answer()

    # --------- ناوبری منوها ---------
    if data == "main":
        await q.edit_message_text("پنل اصلی 🦁☀️", reply_markup=main_menu_kb(u))
        return

    if data == "profile":
        jailed, until = is_jailed(u)
        car = CARS[u["car_key"]]["name"] if u["car_key"] else "ندارد"
        text = (
            f"📊 وضعیت {update.effective_user.first_name}\n\n"
            f"لول: {u['level']} (پیشرفت {u['progress_count']}/{req_for_next_level(u['level']) or '—'})\n"
            f"موجودی: {fmt(u['toman'])}\n"
            f"خانه: لول {u['house_level']}\n"
            f"شغل: {u['job_type'] or 'ندارد'} {('- ' + u['job_team']) if u['job_team'] else ''}\n"
            f"ماشین: {car}\n"
            f"همسران: {u['wives']} | بچه‌ها: {u['kids']}\n"
        )
        if jailed:
            text += f"\n🚔 در زندان هستی تا {until.strftime('%H:%M')} (UTC)"
        await q.edit_message_text(text, reply_markup=back_kb())
        return

    if data == "house":
        price = house_price(u["house_level"] + 1)
        text = (f"🏠 خانه فعلی: لول {u['house_level']}\n"
                f"ارتقا به لول {u['house_level']+1}: {fmt(price)}\n")
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("⬆️ ارتقای خانه", callback_data="house_up")],
            [InlineKeyboardButton("🔙 بازگشت", callback_data="main")],
        ])
        await q.edit_message_text(text, reply_markup=kb)
        return

    if data == "house_up":
        if u["house_level"] >= MAX_LEVEL:
            await q.answer("خانه‌ات همین الان لول ماکسه.", show_alert=True)
            return
        price = house_price(u["house_level"] + 1)
        if u["toman"] < price and uid not in OWNER_IDS:
            await q.answer("پول کافی نداری.", show_alert=True)
            return
        add_toman(uid, -price)
        update_user(uid, house_level=u["house_level"] + 1)
        await q.answer("خانه ارتقا پیدا کرد! ✅", show_alert=True)
        u = get_user(uid)
        await q.edit_message_text(f"🏠 خانه‌ات حالا لول {u['house_level']} شد.", reply_markup=back_kb())
        return

    # --------- شغل ---------
    if data == "job":
        if u["level"] < 2:
            await q.answer("از لول ۲ باز می‌شه.", show_alert=True)
            return
        if u["job_type"]:
            await job_status_view(q, u)
            return
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton(JOBS["azad"]["label"], callback_data="job:azad")],
            [InlineKeyboardButton(JOBS["programmer"]["label"], callback_data="job:programmer")],
            [InlineKeyboardButton(JOBS["doctor"]["label"], callback_data="job:doctor")],
            [InlineKeyboardButton(JOBS["athlete"]["label"], callback_data="job:athlete")],
            [InlineKeyboardButton("🔙 بازگشت", callback_data="main")],
        ])
        await q.edit_message_text("💼 یه شغل انتخاب کن:", reply_markup=kb)
        return

    if data == "job:azad":
        opts = JOBS["azad"]["options"]
        rows = [[InlineKeyboardButton(f"{v['name']} ({fmt(v['income'])}/{v['hours']}س)",
                                       callback_data=f"jobset:azad:{k}")] for k, v in opts.items()]
        rows.append([InlineKeyboardButton("🔙 بازگشت", callback_data="job")])
        await q.edit_message_text("🧑‍🔧 یکی از شغل‌های آزاد رو انتخاب کن:", reply_markup=InlineKeyboardMarkup(rows))
        return

    if data == "job:programmer":
        j = JOBS["programmer"]
        update_user(uid, job_type="programmer", job_sub="", job_team="",
                     job_income=j["income"], job_hours=j["hours"], last_job_collect=now_iso())
        await q.edit_message_text(f"💻 شغل برنامه‌نویس فعال شد. هر {j['hours']} ساعت {fmt(j['income'])} می‌گیری.",
                                   reply_markup=back_kb())
        return

    if data == "job:doctor":
        j = JOBS["doctor"]
        update_user(uid, job_type="doctor", job_sub="", job_team="",
                     job_income=j["income"], job_hours=j["hours"], last_job_collect=now_iso())
        note = "" if u["level"] >= j["active_from_level"] else f"\n(تا لول {j['active_from_level']} درآمدی نداری)"
        await q.edit_message_text(f"🩺 شغل دکتر فعال شد.{note}", reply_markup=back_kb())
        return

    if data == "job:athlete":
        rows = [[InlineKeyboardButton(v["label"], callback_data=f"jobset:athlete:{k}")]
                for k, v in ATHLETE_LEAGUES.items()]
        rows.append([InlineKeyboardButton("🔙 بازگشت", callback_data="job")])
        await q.edit_message_text("🏅 کدوم رشته؟", reply_markup=InlineKeyboardMarkup(rows))
        return

    if data.startswith("jobset:azad:"):
        key = data.split(":")[2]
        v = JOBS["azad"]["options"][key]
        update_user(uid, job_type="azad", job_sub=key, job_team="",
                     job_income=v["income"], job_hours=v["hours"], last_job_collect=now_iso())
        await q.edit_message_text(f"✅ شغل {v['name']} فعال شد. هر {v['hours']} ساعت {fmt(v['income'])} می‌گیری.",
                                   reply_markup=back_kb())
        return

    if data.startswith("jobset:athlete:"):
        league_key = data.split(":")[2]
        assign_random_team(uid, league_key)
        u = get_user(uid)
        league = ATHLETE_LEAGUES[league_key]
        await q.edit_message_text(
            f"🎲 داری منتظر می‌مونی ببینی کدوم تیم می‌خوادت... (بین ۱ تا ۳۰ دقیقه معمولا)\n"
            f"فعلا به‌صورت آزمایشی تیم «{u['job_team']}» انتخابت کرد.\n"
            f"درآمد فعلی: هر {league['hours']} ساعت {fmt(u['job_income'])}",
            reply_markup=back_kb(),
        )
        return

    if data == "job_collect":
        collect_job_income(uid, u)
        u = get_user(uid)
        await q.answer("چک شد ✅", show_alert=False)
        await job_status_view(q, u)
        return

    if data == "job_quit":
        update_user(uid, job_type=None, job_sub=None, job_team=None, job_income=0, job_hours=0)
        await q.edit_message_text("شغلت رو ول کردی.", reply_markup=back_kb())
        return

    # --------- ماشین ---------
    if data == "car":
        if u["level"] < 3:
            await q.answer("از لول ۳ باز می‌شه.", show_alert=True)
            return
        rows = [[InlineKeyboardButton(f"{v['name']} ({v['seats']} نفره - {fmt(v['price'])})",
                                       callback_data=f"carbuy:{k}")] for k, v in CARS.items()]
        rows.append([InlineKeyboardButton("🔙 بازگشت", callback_data="main")])
        cur = f"\nماشین فعلی: {CARS[u['car_key']]['name']}" if u["car_key"] else ""
        await q.edit_message_text(f"🚗 خرید ماشین:{cur}", reply_markup=InlineKeyboardMarkup(rows))
        return

    if data.startswith("carbuy:"):
        key = data.split(":")[1]
        v = CARS[key]
        if v["seats"] < family_size(u):
            await q.answer("این ماشین جای کل خانواده‌ت رو نداره.", show_alert=True)
            return
        if u["toman"] < v["price"] and uid not in OWNER_IDS:
            await q.answer("پول کافی نداری.", show_alert=True)
            return
        add_toman(uid, -v["price"])
        update_user(uid, car_key=key)
        await q.edit_message_text(f"✅ {v['name']} خریداری شد. حالا +{fmt(CAR_INCOME_BONUS)} به درآمد شغلیت اضافه می‌شه.",
                                   reply_markup=back_kb())
        return

    # --------- ازدواج ---------
    if data == "marriage":
        if u["level"] < 4:
            await q.answer("از لول ۴ باز می‌شه.", show_alert=True)
            return
        next_wife_no = u["wives"] + 1
        if next_wife_no > 3:
            await q.answer("همین الان ۳ همسر داری (سقف).", show_alert=True)
            return
        need_level = MARRIAGE_LEVELS[next_wife_no]
        if u["level"] < need_level:
            await q.answer(f"برای همسر شماره {next_wife_no} باید لول {need_level} باشی.", show_alert=True)
            return
        last = parse_iso(u["last_marriage_attempt"])
        if last and datetime.utcnow() - last < timedelta(hours=MARRIAGE_COOLDOWN_HOURS):
            remain = timedelta(hours=MARRIAGE_COOLDOWN_HOURS) - (datetime.utcnow() - last)
            await q.answer(f"باید {int(remain.total_seconds()//60)} دقیقه دیگه صبر کنی.", show_alert=True)
            return
        needed_house = family_size(u) + 1
        if u["house_level"] < needed_house:
            await q.answer(f"خونه‌ت کوچیکه! اول خونه رو به لول {needed_house} ارتقا بده.", show_alert=True)
            update_user(uid, last_marriage_attempt=now_iso())
            return
        update_user(uid, last_marriage_attempt=now_iso())
        if random.random() < MARRIAGE_SUCCESS_CHANCE:
            update_user(uid, wives=u["wives"] + 1)
            await q.edit_message_text("💍 بله رو گفت! تبریک، همسر جدید گرفتی.", reply_markup=back_kb())
        else:
            await q.edit_message_text("💔 جواب رد شنیدی. بعد از ۵ ساعت دوباره امتحان کن.", reply_markup=back_kb())
        return

    # --------- بچه ---------
    if data == "kids":
        if u["level"] < KIDS_MIN_LEVEL:
            await q.answer(f"از لول {KIDS_MIN_LEVEL} باز می‌شه.", show_alert=True)
            return
        if u["wives"] < 1:
            await q.answer("اول باید ازدواج کنی.", show_alert=True)
            return
        max_allowed = min(KIDS_MAX_TOTAL, u["wives"] * KIDS_PER_WIFE)
        if u["kids"] >= max_allowed:
            await q.answer("به سقف تعداد بچه‌هات رسیدی.", show_alert=True)
            return
        needed_house = family_size(u) + 1
        if u["house_level"] < needed_house:
            await q.answer(f"خونه‌ت کوچیکه! اول خونه رو به لول {needed_house} ارتقا بده.", show_alert=True)
            return
        update_user(uid, kids=u["kids"] + 1)
        await q.edit_message_text("👶 تبریک! صاحب یه بچه‌ی جدید شدی.", reply_markup=back_kb())
        return

    # --------- سرقت ---------
    if data == "rob":
        if u["level"] < 6:
            await q.answer("از لول ۶ باز می‌شه.", show_alert=True)
            return
        jailed, until = is_jailed(u)
        if jailed:
            await q.answer(f"تو زندانی! تا {until.strftime('%H:%M')} (UTC) صبر کن.", show_alert=True)
            return
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🏦 سرقت از بانک", callback_data="rob:bank")],
            [InlineKeyboardButton("🏚 دزدی از خونه", callback_data="rob:house")],
            [InlineKeyboardButton("🏪 دزدی از مغازه", callback_data="rob:shop")],
            [InlineKeyboardButton("🔙 بازگشت", callback_data="main")],
        ])
        await q.edit_message_text("🦹 پنل سرقت:", reply_markup=kb)
        return

    if data == "rob:bank":
        rows = []
        for k, b in BANKS.items():
            pot = get_bank_pot(k)
            rows.append([InlineKeyboardButton(f"{b['name']} ({fmt(pot)})", callback_data=f"robbank:{k}")])
        rows.append([InlineKeyboardButton("🔙 بازگشت", callback_data="rob")])
        await q.edit_message_text("🏦 کدوم بانک؟", reply_markup=InlineKeyboardMarkup(rows))
        return

    if data.startswith("robbank:"):
        key = data.split(":")[1]
        do_bank_robbery(update, context, uid, key)
        return

    if data == "rob:house":
        do_simple_robbery(update, context, uid, "house")
        return

    if data == "rob:shop":
        do_simple_robbery(update, context, uid, "shop")
        return

    # --------- بازی‌ها ---------
    if data == "games":
        text = ("🎮 برای شروع بازی یکی از این‌ها رو تایپ کن:\n\n"
                "«دوز 5000» → بازی دوز با شرط ۵۰۰۰ تومان\n"
                "«شرط 5000» → بازی سنگ‌کاغذ‌قیچی با شرط ۵۰۰۰ تومان")
        await q.edit_message_text(text, reply_markup=back_kb())
        return

    if data.startswith("join:"):
        gid = data.split(":")[1]
        game = PENDING_GAMES.get(gid)
        if not game:
            await q.answer("این بازی دیگه معتبر نیست.", show_alert=True)
            return
        if uid == game["p1"]:
            await q.answer("نمی‌تونی با خودت بازی کنی!", show_alert=True)
            return
        u2 = get_user(uid, update.effective_user.username)
        if u2["toman"] < game["amount"] and uid not in OWNER_IDS:
            await q.answer("پول کافی برای این شرط نداری.", show_alert=True)
            return
        add_toman(game["p1"], -game["amount"])
        add_toman(uid, -game["amount"])
        game["p2"] = uid
        game["p2_name"] = update.effective_user.first_name
        del PENDING_GAMES[gid]
        if game["kind"] == "doz":
            ACTIVE_DOZ[gid] = {"board": [None]*9, "turn": game["p1"], "players": game,
                                "symbols": {game["p1"]: "X", uid: "O"}}
            await q.edit_message_text(
                f"دوز شروع شد! نوبت {game['p1_name']} (❌)",
                reply_markup=doz_board_kb(gid, [None]*9),
            )
        else:
            ACTIVE_RPS[gid] = {"players": game, "choices": {}}
            kb = InlineKeyboardMarkup([[
                InlineKeyboardButton("🪨 سنگ", callback_data=f"rps:{gid}:rock"),
                InlineKeyboardButton("📄 کاغذ", callback_data=f"rps:{gid}:paper"),
                InlineKeyboardButton("✂️ قیچی", callback_data=f"rps:{gid}:scissors"),
            ]])
            await q.edit_message_text(
                f"بازی شروع شد بین {game['p1_name']} و {game['p2_name']}!\nهر دو نفر یکی رو انتخاب کنید (فقط شما دو نفر می‌بینید نتیجه رو):",
                reply_markup=kb,
            )
        return

    if data.startswith("doz:"):
        _, gid, idx = data.split(":")
        idx = int(idx)
        game = ACTIVE_DOZ.get(gid)
        if not game:
            await q.answer("این بازی تمومه.", show_alert=True)
            return
        players = game["players"]
        if uid not in (players["p1"], players["p2"]):
            await q.answer("این بازی مال تو نیست!", show_alert=True)
            return
        if uid != game["turn"]:
            await q.answer("نوبت تو نیست!", show_alert=True)
            return
        if game["board"][idx] is not None:
            await q.answer("این خونه پره!", show_alert=True)
            return
        game["board"][idx] = game["symbols"][uid]
        winner = check_doz_winner(game["board"])
        if winner:
            del ACTIVE_DOZ[gid]
            pot = players["amount"] * 2
            if winner == "draw":
                add_toman(players["p1"], players["amount"])
                add_toman(players["p2"], players["amount"])
                await q.edit_message_text("🤝 مساوی شد! پول هرکی به خودش برگشت.",
                                           reply_markup=doz_board_kb(gid, game["board"]))
            else:
                winner_id = players["p1"] if winner == "X" else players["p2"]
                add_toman(winner_id, pot)
                winner_name = players["p1_name"] if winner == "X" else players["p2_name"]
                await q.edit_message_text(f"🏆 {winner_name} برنده شد و {fmt(pot)} گرفت!",
                                           reply_markup=doz_board_kb(gid, game["board"]))
            return
        game["turn"] = players["p2"] if uid == players["p1"] else players["p1"]
        turn_name = players["p1_name"] if game["turn"] == players["p1"] else players["p2_name"]
        await q.edit_message_text(f"نوبت {turn_name}", reply_markup=doz_board_kb(gid, game["board"]))
        return

    if data.startswith("rps:"):
        _, gid, choice = data.split(":")
        game = ACTIVE_RPS.get(gid)
        if not game:
            await q.answer("این بازی تمومه.", show_alert=True)
            return
        players = game["players"]
        if uid not in (players["p1"], players["p2"]):
            await q.answer("این بازی مال تو نیست!", show_alert=True)
            return
        game["choices"][uid] = choice
        await q.answer("انتخابت ثبت شد ✅")
        if len(game["choices"]) < 2:
            return
        del ACTIVE_RPS[gid]
        c1, c2 = game["choices"][players["p1"]], game["choices"][players["p2"]]
        pot = players["amount"] * 2
        result = rps_winner(c1, c2)
        names = {"rock": "🪨 سنگ", "paper": "📄 کاغذ", "scissors": "✂️ قیچی"}
        text = f"{players['p1_name']}: {names[c1]}\n{players['p2_name']}: {names[c2]}\n\n"
        if result == "draw":
            add_toman(players["p1"], players["amount"])
            add_toman(players["p2"], players["amount"])
            text += "🤝 مساوی شد! پول هرکی به خودش برگشت."
        elif result == 1:
            add_toman(players["p1"], pot)
            text += f"🏆 {players['p1_name']} برد و {fmt(pot)} گرفت."
        else:
            add_toman(players["p2"], pot)
            text += f"🏆 {players['p2_name']} برد و {fmt(pot)} گرفت."
        await q.edit_message_text(text)
        return

    # --------- لیدربرد ---------
    if data == "lb":
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔥 بیشترین لول", callback_data="lb:level")],
            [InlineKeyboardButton("💰 پردرآمدترین‌ها", callback_data="lb:toman")],
            [InlineKeyboardButton("💼 درآمد شغلی", callback_data="lb:job")],
            [InlineKeyboardButton("🦹 درآمد سرقت", callback_data="lb:rob")],
            [InlineKeyboardButton("🔙 بازگشت", callback_data="main")],
        ])
        await q.edit_message_text("🏆 لیدربرد کدوم بخش؟", reply_markup=kb)
        return

    if data.startswith("lb:"):
        cat = data.split(":")[1]
        col = {"level": "level", "toman": "toman", "job": "job_total_earned", "rob": "rob_total_earned"}[cat]
        conn = db()
        rows = conn.execute(f"SELECT username, {col} as val FROM users ORDER BY val DESC LIMIT 10").fetchall()
        conn.close()
        text = "🏆 نتایج:\n\n"
        for i, r in enumerate(rows, 1):
            name = r["username"] or "کاربر ناشناس"
            val = r["val"]
            val_str = fmt(val) if cat != "level" else str(val)
            text += f"{i}. {name} — {val_str}\n"
        await q.edit_message_text(text or "هنوز داده‌ای نیست.", reply_markup=back_kb("lb"))
        return


async def job_status_view(q, u):
    league_note = ""
    if u["job_type"] == "athlete" and u["job_team"]:
        league_note = f"\nتیم: {u['job_team']}"
    text = (f"💼 شغل فعلی: {u['job_type']}{league_note}\n"
            f"درآمد: هر {u['job_hours']} ساعت {fmt(u['job_income'])}"
            + (f" (+{fmt(CAR_INCOME_BONUS)} به‌خاطر ماشین)" if u["car_key"] else ""))
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("💵 دریافت حقوق", callback_data="job_collect")],
        [InlineKeyboardButton("❌ رها کردن شغل", callback_data="job_quit")],
        [InlineKeyboardButton("🔙 بازگشت", callback_data="main")],
    ])
    await q.edit_message_text(text, reply_markup=kb)


def collect_job_income(uid, u):
    if not u["job_type"]:
        return 0
    jailed, _ = is_jailed(u)
    if jailed:
        return 0
    last = parse_iso(u["last_job_collect"]) or datetime.utcnow()
    elapsed_hours = (datetime.utcnow() - last).total_seconds() / 3600
    if elapsed_hours < u["job_hours"]:
        return 0
    cycles = int(elapsed_hours // u["job_hours"]) if u["job_hours"] else 0
    if cycles <= 0:
        return 0
    income = u["job_income"]
    if u["job_type"] == "doctor" and u["level"] < JOBS["doctor"]["active_from_level"]:
        income = 0
    total = income * cycles
    if u["car_key"]:
        total += CAR_INCOME_BONUS * cycles
    add_toman(uid, total)
    update_user(uid, last_job_collect=now_iso(), job_total_earned=u["job_total_earned"] + total)
    return total


def assign_random_team(uid, league_key):
    league = ATHLETE_LEAGUES[league_key]
    teams = league["teams"]
    team = random.choice(teams)
    n = len(teams)
    rank = teams.index(team)  # 0 = بهترین فرض می‌شود چون لیست اول به آخر چیده شده
    income = round(league["worst_income"] + (league["best_income"] - league["worst_income"]) * (n - 1 - rank) / (n - 1))
    if team == league["best_team"]:
        income = league["best_income"]
    if team == league["worst_team"]:
        income = league["worst_income"]
    update_user(uid, job_type="athlete", job_sub=league_key, job_team=team,
                job_income=income, job_hours=league["hours"],
                last_job_collect=now_iso(), last_team_change=now_iso())


def get_bank_pot(key):
    conn = db()
    row = conn.execute("SELECT * FROM bank_pots WHERE bank_key=?", (key,)).fetchone()
    b = BANKS[key]
    last_reset = parse_iso(row["last_reset"])
    if datetime.utcnow() - last_reset > timedelta(hours=b["hours"]):
        amount = random.randint(b["min"], b["max"])
        conn.execute("UPDATE bank_pots SET amount=?, last_reset=? WHERE bank_key=?",
                     (amount, now_iso(), key))
        conn.commit()
        conn.close()
        return amount
    amount = row["amount"]
    conn.close()
    return amount


def do_bank_robbery(update, context, uid, bank_key):
    q = update.callback_query
    u = get_user(uid)
    pot = get_bank_pot(bank_key)
    if random.random() < BANK_ARREST_CHANCE:
        jail_user(uid)
        context.application.create_task(q.edit_message_text(
            f"🚔 دستگیر شدی! {JAIL_HOURS} ساعت میری زندان و هیچ درآمدی نداری.", reply_markup=back_kb()))
        return
    add_toman(uid, pot)
    update_user(uid, rob_total_earned=u["rob_total_earned"] + pot)
    # بعد از سرقت، پول بانک صفر و منتظر ری‌ست بعدی می‌مونه
    conn = db()
    conn.execute("UPDATE bank_pots SET amount=0 WHERE bank_key=?", (bank_key,))
    conn.commit()
    conn.close()
    context.application.create_task(q.edit_message_text(
        f"💰 موفق شدی! {fmt(pot)} از {BANKS[bank_key]['name']} بردی.", reply_markup=back_kb()))


def do_simple_robbery(update, context, uid, kind):
    q = update.callback_query
    u = get_user(uid)
    field = "last_rob_house" if kind == "house" else "last_rob_shop"
    last = parse_iso(u[field])
    if last and datetime.utcnow() - last < timedelta(minutes=PERSONAL_ROB_COOLDOWN_MIN):
        remain = timedelta(minutes=PERSONAL_ROB_COOLDOWN_MIN) - (datetime.utcnow() - last)
        context.application.create_task(
            q.answer(f"باید {int(remain.total_seconds()//60)} دقیقه دیگه صبر کنی.", show_alert=True))
        return
    update_user(uid, **{field: now_iso()})
    if kind == "house":
        lo, hi, chance = HOUSE_ROB_MIN, HOUSE_ROB_MAX, HOUSE_ARREST_CHANCE
        label = "خونه"
    else:
        lo, hi, chance = SHOP_ROB_MIN, SHOP_ROB_MAX, SHOP_ARREST_CHANCE
        label = "مغازه"
    if random.random() < chance:
        jail_user(uid)
        context.application.create_task(q.edit_message_text(
            f"🚔 حین دزدی از {label} گرفتنت! {JAIL_HOURS} ساعت میری زندان.", reply_markup=back_kb()))
        return
    amount = random.randint(lo, hi)
    add_toman(uid, amount)
    update_user(uid, rob_total_earned=u["rob_total_earned"] + amount)
    context.application.create_task(q.edit_message_text(
        f"💰 موفق شدی! {fmt(amount)} از دزدی {label} بردی.", reply_markup=back_kb()))


def jail_user(uid):
    until = datetime.utcnow() + timedelta(hours=JAIL_HOURS)
    update_user(uid, jailed_until=until.isoformat())


def rps_winner(c1, c2):
    if c1 == c2:
        return "draw"
    beats = {"rock": "scissors", "paper": "rock", "scissors": "paper"}
    return 1 if beats[c1] == c2 else 2


# ------------------------- هندلر پیام‌های متنی ---------------------------

async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg or not msg.text:
        return
    text = msg.text.strip()
    uid = update.effective_user.id
    uname = update.effective_user.username or update.effective_user.first_name

    if await owner_admin_handler(update, context):
        return
    if await game_text_handler(update, context):
        return

    if text == MENU_TRIGGER:
        u = get_user(uid, uname)
        await msg.reply_text("پنل اصلی 🦁☀️", reply_markup=main_menu_kb(u))
        return

    if text == HELP_TRIGGER:
        await cmd_help(update, context)
        return

    if text == IRAN_TRIGGER:
        u = get_user(uid, uname)
        jailed, until = is_jailed(u)
        if jailed:
            await msg.reply_text(f"🚔 تو زندانی! تا {until.strftime('%H:%M')} (UTC) نمی‌تونی.")
            return
        last = parse_iso(u["last_iran_time"])
        if last and datetime.utcnow() - last < timedelta(minutes=IRAN_COOLDOWN_MIN):
            remain = timedelta(minutes=IRAN_COOLDOWN_MIN) - (datetime.utcnow() - last)
            secs = int(remain.total_seconds())
            await msg.reply_text(f"⏳ {secs // 60} دقیقه و {secs % 60} ثانیه دیگه صبر کن.")
            return
        reward = random.randint(IRAN_REWARD_MIN, IRAN_REWARD_MAX)
        add_toman(uid, reward)
        update_user(uid, last_iran_time=now_iso())
        u = get_user(uid)
        level_msgs = apply_iran_progress(u)
        u = get_user(uid)
        need = req_for_next_level(u["level"])
        text_out = (f"🦁☀️ گرفتی: {fmt(reward)}\n"
                    f"موجودی: {fmt(u['toman'])}\n"
                    f"لول: {u['level']} ({u['progress_count']}/{need if need else 'MAX'})")
        if level_msgs:
            text_out += "\n\n" + "\n".join(level_msgs)
        await msg.reply_text(text_out)
        return


# ================================ main ===================================

def build_app():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CallbackQueryHandler(callback_router))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))
    return app


if __name__ == "__main__":
    application = build_app()
    log.info("ربات در حال اجراست...")
    application.run_polling()
