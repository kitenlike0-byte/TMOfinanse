# database.py
import sqlite3
import datetime

DB_PATH = "app_finance.db"

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def init_db():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY, lang TEXT DEFAULT 'ru', currency TEXT DEFAULT 'BYN',
        premium_reports_purchased INTEGER DEFAULT 0, theme TEXT DEFAULT 'dark',
        xp INTEGER DEFAULT 0, level INTEGER DEFAULT 1, streak INTEGER DEFAULT 0,
        freezes INTEGER DEFAULT 1, active_skin TEXT DEFAULT 'default',
        unlocked_skins TEXT DEFAULT 'default', last_action_date TEXT DEFAULT '',
        onboarding_done INTEGER DEFAULT 0, unlocked_achievements TEXT DEFAULT '')""")
    c.execute("""CREATE TABLE IF NOT EXISTS operations (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, type TEXT,
        amount REAL, orig_currency TEXT, amount_rub REAL, category TEXT, date TEXT,
        FOREIGN KEY (user_id) REFERENCES users(user_id))""")
    c.execute("""CREATE TABLE IF NOT EXISTS goals (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT,
        target REAL, current REAL DEFAULT 0, FOREIGN KEY (user_id) REFERENCES users(user_id))""")
    c.execute("""CREATE TABLE IF NOT EXISTS custom_categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, type TEXT, name TEXT,
        FOREIGN KEY (user_id) REFERENCES users(user_id))""")
    c.execute("""CREATE TABLE IF NOT EXISTS feedback (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, text TEXT, date TEXT)""")
    for col, defn in [("onboarding_done","INTEGER DEFAULT 0"),("level","INTEGER DEFAULT 1"),("unlocked_achievements","TEXT DEFAULT ''")]:
        try: c.execute(f"ALTER TABLE users ADD COLUMN {col} {defn}")
        except: pass
    conn.commit()
    conn.close()

ACHIEVEMENTS = {
    "first_income":  {"title":"Первый доход",       "desc":"Внесли первый доход",         "icon":"💰","xp":50},
    "first_expense": {"title":"Первый расход",      "desc":"Записали первый расход",       "icon":"💸","xp":50},
    "streak_3":      {"title":"3 дня подряд",       "desc":"Стрик 3 дня",                 "icon":"🔥","xp":75},
    "streak_7":      {"title":"Неделя силы",        "desc":"Стрик 7 дней",                "icon":"⚡","xp":150},
    "streak_30":     {"title":"Месяц дисциплины",   "desc":"Стрик 30 дней",               "icon":"🏆","xp":500},
    "goal_created":  {"title":"Мечтатель",          "desc":"Создали первую копилку",       "icon":"🎯","xp":40},
    "goal_complete": {"title":"Цель достигнута!",   "desc":"Заполнили копилку полностью",  "icon":"🌟","xp":200},
    "tx_10":         {"title":"Занятой бухгалтер",  "desc":"10 операций внесено",          "icon":"📒","xp":60},
    "tx_50":         {"title":"Финансовый маньяк",  "desc":"50 операций внесено",          "icon":"📊","xp":100},
    "lootbox_first": {"title":"Удача улыбнулась",   "desc":"Открыли первый лутбокс",       "icon":"📦","xp":30},
    "all_skins":     {"title":"Коллекционер",       "desc":"Разблокированы все облики",    "icon":"🦒","xp":300},
    "level_5":       {"title":"Опытный инвестор",   "desc":"Достигли 5-го уровня",         "icon":"🎖️","xp":0},
}

def check_and_grant_achievements(user_id: int) -> list:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    u = dict(c.fetchone())
    unlocked = set(filter(None, u["unlocked_achievements"].split(",")))
    c.execute("SELECT COUNT(*) as n FROM operations WHERE user_id=? AND type='income'", (user_id,))
    inc_cnt = c.fetchone()["n"]
    c.execute("SELECT COUNT(*) as n FROM operations WHERE user_id=? AND type='expense'", (user_id,))
    exp_cnt = c.fetchone()["n"]
    c.execute("SELECT COUNT(*) as n FROM operations WHERE user_id=?", (user_id,))
    total = c.fetchone()["n"]
    c.execute("SELECT COUNT(*) as n FROM goals WHERE user_id=?", (user_id,))
    goals_n = c.fetchone()["n"]
    c.execute("SELECT COUNT(*) as n FROM goals WHERE user_id=? AND current>=target AND target>0", (user_id,))
    goals_done = c.fetchone()["n"]
    level, _, _ = get_level_from_xp(u["xp"])
    skins = len([s for s in u["unlocked_skins"].split(",") if s])
    cands = []
    if inc_cnt >= 1: cands.append("first_income")
    if exp_cnt >= 1: cands.append("first_expense")
    if u["streak"] >= 3: cands.append("streak_3")
    if u["streak"] >= 7: cands.append("streak_7")
    if u["streak"] >= 30: cands.append("streak_30")
    if goals_n >= 1: cands.append("goal_created")
    if goals_done >= 1: cands.append("goal_complete")
    if total >= 10: cands.append("tx_10")
    if total >= 50: cands.append("tx_50")
    if skins >= 6: cands.append("all_skins")
    if level >= 5: cands.append("level_5")
    new_ones = [k for k in cands if k not in unlocked]
    for k in new_ones:
        unlocked.add(k)
        if ACHIEVEMENTS[k]["xp"]:
            c.execute("UPDATE users SET xp=xp+? WHERE user_id=?", (ACHIEVEMENTS[k]["xp"], user_id))
    if new_ones:
        c.execute("UPDATE users SET unlocked_achievements=? WHERE user_id=?", (",".join(unlocked), user_id))
        conn.commit()
    conn.close()
    return [{"key": k, **ACHIEVEMENTS[k]} for k in new_ones]

def get_user_achievements(user_id: int) -> list:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT unlocked_achievements FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    unlocked = set(filter(None, row["unlocked_achievements"].split(","))) if row and row["unlocked_achievements"] else set()
    return [{**meta, "key": key, "unlocked": key in unlocked} for key, meta in ACHIEVEMENTS.items()]

def get_or_create_user(user_id: int) -> dict:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    if not row:
        c.execute("INSERT INTO users (user_id, lang, currency) VALUES (?, 'ru', 'BYN')", (user_id,))
        conn.commit()
        c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone()
    conn.close()
    return dict(row)

def update_user_settings(user_id: int, lang: str, currency: str, theme: str):
    conn = get_conn()
    conn.execute("UPDATE users SET lang=?,currency=?,theme=? WHERE user_id=?", (lang,currency,theme,user_id))
    conn.commit()
    conn.close()

def complete_onboarding(user_id: int, currency: str):
    conn = get_conn()
    conn.execute("UPDATE users SET onboarding_done=1,currency=? WHERE user_id=?", (currency,user_id))
    conn.commit()
    conn.close()

def get_level_from_xp(xp: int):
    level, rem = 1, xp
    while rem >= level * 100:
        rem -= level * 100
        level += 1
    return level, rem, level * 100

def add_transaction(user_id: int, tx_type: str, amount: float, currency: str, amount_rub: float, category: str) -> dict:
    date_str = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")
    today_str = datetime.datetime.now().strftime("%Y-%m-%d")
    conn = get_conn()
    c = conn.cursor()
    c.execute("INSERT INTO operations (user_id,type,amount,orig_currency,amount_rub,category,date) VALUES (?,?,?,?,?,?,?)",
              (user_id,tx_type,amount,currency,amount_rub,category,date_str))
    c.execute("SELECT last_action_date,streak,xp FROM users WHERE user_id=?", (user_id,))
    u = c.fetchone()
    yesterday = (datetime.datetime.now()-datetime.timedelta(days=1)).strftime("%Y-%m-%d")
    if u["last_action_date"] != today_str:
        new_streak = u["streak"]+1 if u["last_action_date"]==yesterday else 1
    else:
        new_streak = u["streak"]
    old_level, _, _ = get_level_from_xp(u["xp"])
    c.execute("UPDATE users SET xp=xp+15,streak=?,last_action_date=? WHERE user_id=?", (new_streak,today_str,user_id))
    conn.commit()
    c.execute("SELECT xp FROM users WHERE user_id=?", (user_id,))
    new_xp = c.fetchone()["xp"]
    new_level, _, _ = get_level_from_xp(new_xp)
    conn.close()
    return {"leveled_up": new_level > old_level, "new_level": new_level}

def get_user_operations(user_id: int) -> list:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id,type,amount,orig_currency,amount_rub,category,date FROM operations WHERE user_id=? ORDER BY id DESC", (user_id,))
    result = [dict(r) for r in c.fetchall()]
    conn.close()
    return result

def delete_operation(op_id: int, user_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM operations WHERE id=? AND user_id=?", (op_id,user_id))
    conn.commit()
    conn.close()

def get_analytics(user_id: int, currency_rate: float) -> dict:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT type,amount_rub,category,date FROM operations WHERE user_id=?", (user_id,))
    ops = [dict(r) for r in c.fetchall()]
    conn.close()
    now = datetime.datetime.now()
    this_m = now.strftime("%m.%Y")
    last_m = (now.replace(day=1)-datetime.timedelta(days=1)).strftime("%m.%Y")
    def mof(d):
        p = d.split(" ")[0].split(".")
        return f"{p[1]}.{p[2]}" if len(p)==3 else ""
    r = currency_rate
    this_inc = sum(o["amount_rub"] for o in ops if o["type"]=="income" and mof(o["date"])==this_m)
    this_exp = sum(o["amount_rub"] for o in ops if o["type"]=="expense" and mof(o["date"])==this_m)
    last_inc = sum(o["amount_rub"] for o in ops if o["type"]=="income" and mof(o["date"])==last_m)
    last_exp = sum(o["amount_rub"] for o in ops if o["type"]=="expense" and mof(o["date"])==last_m)
    avg_daily = (this_exp/now.day) if now.day else 0
    cat = {}
    for o in ops:
        if o["type"]=="expense" and mof(o["date"])==this_m:
            cat[o["category"]] = cat.get(o["category"],0)+o["amount_rub"]
    top = sorted(cat.items(),key=lambda x:-x[1])[:5]
    weekly = {}
    for o in ops:
        try:
            d = datetime.datetime.strptime(o["date"].split(" ")[0],"%d.%m.%Y")
            wk = d.strftime("%W/%Y")
            if wk not in weekly: weekly[wk] = {"inc":0,"exp":0,"label":d.strftime("%d %b")}
            weekly[wk]["inc" if o["type"]=="income" else "exp"] += o["amount_rub"]*r
        except: pass
    return {
        "this_month":{"income":round(this_inc*r,2),"expense":round(this_exp*r,2)},
        "last_month":{"income":round(last_inc*r,2),"expense":round(last_exp*r,2)},
        "avg_daily_expense":round(avg_daily*r,2),
        "forecast_expense":round(avg_daily*30*r,2),
        "top_categories":[{"cat":k,"amount":round(v*r,2)} for k,v in top],
        "weekly":[{"label":v["label"],"inc":round(v["inc"],2),"exp":round(v["exp"],2)} for _,v in sorted(weekly.items())[-8:]],
    }

def process_streak_action(user_id: int, action_type: str) -> dict:
    today = datetime.datetime.now().strftime("%Y-%m-%d")
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT last_action_date,streak,freezes FROM users WHERE user_id=?", (user_id,))
    u = c.fetchone()
    msg = ""
    if action_type=="no_operations" and u["last_action_date"]!=today:
        c.execute("UPDATE users SET streak=streak+1,xp=xp+10,last_action_date=? WHERE user_id=?", (today,user_id))
        msg = "⚖️ Стрик продлён! +10 XP"
    elif action_type=="freeze" and u["freezes"]>0:
        c.execute("UPDATE users SET freezes=freezes-1,streak=streak+1,last_action_date=? WHERE user_id=?", (today,user_id))
        msg = "❄️ Заморозка использована!"
    else:
        msg = "Уже отмечено сегодня" if action_type=="no_operations" else "Нет заморозок"
    conn.commit(); conn.close()
    return {"success":True,"msg":msg}

def burn_expired_streaks():
    today = datetime.datetime.now().strftime("%Y-%m-%d")
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT user_id,freezes FROM users WHERE last_action_date<? AND streak>0", (today,))
    for u in c.fetchall():
        if u["freezes"]>0: c.execute("UPDATE users SET freezes=freezes-1,last_action_date=? WHERE user_id=?", (today,u["user_id"]))
        else: c.execute("UPDATE users SET streak=0 WHERE user_id=?", (u["user_id"],))
    conn.commit(); conn.close()

def add_goal(user_id,title,target):
    conn=get_conn(); conn.execute("INSERT INTO goals (user_id,title,target) VALUES (?,?,?)",(user_id,title,target)); conn.commit(); conn.close()

def deposit_goal(goal_id,amount):
    conn=get_conn(); conn.execute("UPDATE goals SET current=MIN(current+?,target) WHERE id=?",(amount,goal_id)); conn.commit(); conn.close()

def get_user_goals(user_id):
    conn=get_conn(); c=conn.cursor(); c.execute("SELECT id,title,target,current FROM goals WHERE user_id=?",(user_id,))
    r=[dict(x) for x in c.fetchall()]; conn.close(); return r

def add_custom_category(user_id,cat_type,name):
    conn=get_conn(); conn.execute("INSERT INTO custom_categories (user_id,type,name) VALUES (?,?,?)",(user_id,cat_type,name)); conn.commit(); conn.close()

def delete_custom_category(cat_id,user_id):
    conn=get_conn(); conn.execute("DELETE FROM custom_categories WHERE id=? AND user_id=?",(cat_id,user_id)); conn.commit(); conn.close()

def get_custom_categories(user_id):
    conn=get_conn(); c=conn.cursor(); c.execute("SELECT id,type,name FROM custom_categories WHERE user_id=?",(user_id,))
    r=[dict(x) for x in c.fetchall()]; conn.close(); return r

def open_lootbox(user_id):
    import random
    conn=get_conn(); c=conn.cursor()
    c.execute("SELECT unlocked_skins FROM users WHERE user_id=?",(user_id,))
    unlocked=c.fetchone()["unlocked_skins"].split(",")
    pool=["beach","cyber","royal","wallstreet","sheikh","freeze_bonus","xp_bonus","xp_bonus"]
    reward=random.choice(pool); msg=""
    if reward=="freeze_bonus": c.execute("UPDATE users SET freezes=freezes+1 WHERE user_id=?",(user_id,)); msg="Добавлена 1 Заморозка!"
    elif reward=="xp_bonus": c.execute("UPDATE users SET xp=xp+150 WHERE user_id=?",(user_id,)); msg="Получено +150 XP!"
    else:
        if reward not in unlocked:
            unlocked.append(reward); c.execute("UPDATE users SET unlocked_skins=? WHERE user_id=?",(",".join(unlocked),user_id)); msg="Уникальный облик разблокирован!"
        else: c.execute("UPDATE users SET xp=xp+100 WHERE user_id=?",(user_id,)); msg="Повторка! +100 XP"
    conn.commit(); conn.close()
    return {"reward":reward,"msg":msg}

def select_skin(user_id,skin):
    conn=get_conn(); conn.execute("UPDATE users SET active_skin=? WHERE user_id=?",(skin,user_id)); conn.commit(); conn.close()

def save_feedback(user_id,text):
    conn=get_conn(); conn.execute("INSERT INTO feedback (user_id,text,date) VALUES (?,?,?)",(user_id,text,datetime.datetime.now().strftime("%d.%m.%Y %H:%M"))); conn.commit(); conn.close()

def dev_unlock(user_id):
    all_skins="default,beach,cyber,royal,wallstreet,sheikh"
    all_ach=",".join(ACHIEVEMENTS.keys())
    conn=get_conn()
    conn.execute("UPDATE users SET premium_reports_purchased=1,xp=9999,freezes=10,unlocked_skins=?,unlocked_achievements=? WHERE user_id=?",(all_skins,all_ach,user_id))
    conn.commit(); conn.close()


# ══════════════════════════════════════════
# NEW TABLES: recurring payments, shared goals, weekly digest
# ══════════════════════════════════════════

def init_extra_tables():
    conn = get_conn()
    c = conn.cursor()

    c.execute("""CREATE TABLE IF NOT EXISTS recurring_payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        amount REAL NOT NULL,
        currency TEXT DEFAULT 'BYN',
        day_of_month INTEGER NOT NULL,
        category TEXT DEFAULT 'Другое',
        active INTEGER DEFAULT 1,
        last_notified TEXT DEFAULT ''
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS shared_goals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        target REAL NOT NULL,
        current REAL DEFAULT 0,
        created_by INTEGER NOT NULL,
        invite_code TEXT UNIQUE NOT NULL,
        created_at TEXT
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS shared_goal_members (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        goal_id INTEGER NOT NULL,
        account_id INTEGER NOT NULL,
        contributed REAL DEFAULT 0,
        FOREIGN KEY (goal_id) REFERENCES shared_goals(id)
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS weekly_digests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id INTEGER NOT NULL,
        week_key TEXT NOT NULL,
        content TEXT,
        created_at TEXT,
        UNIQUE(account_id, week_key)
    )""")

    # Привязка существующих user_id (telegram-style) к account_id (новая авторизация)
    # operations/goals/users используют user_id — на сайте user_id = account_id
    conn.commit()
    conn.close()


# ── RECURRING PAYMENTS ────────────────────────────────────

def add_recurring_payment(user_id: int, title: str, amount: float, currency: str, day_of_month: int, category: str):
    conn = get_conn()
    conn.execute(
        "INSERT INTO recurring_payments (account_id,title,amount,currency,day_of_month,category) VALUES (?,?,?,?,?,?)",
        (user_id, title, amount, currency, day_of_month, category)
    )
    conn.commit()
    conn.close()


def get_recurring_payments(user_id: int) -> list:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM recurring_payments WHERE account_id=? AND active=1 ORDER BY day_of_month", (user_id,))
    result = [dict(r) for r in c.fetchall()]
    conn.close()
    return result


def delete_recurring_payment(payment_id: int, user_id: int):
    conn = get_conn()
    conn.execute("UPDATE recurring_payments SET active=0 WHERE id=? AND account_id=?", (payment_id, user_id))
    conn.commit()
    conn.close()


def get_upcoming_payment(user_id: int) -> dict | None:
    """Возвращает ближайший регулярный платёж в этом месяце."""
    payments = get_recurring_payments(user_id)
    if not payments:
        return None
    today = datetime.datetime.now().day
    upcoming = [p for p in payments if p["day_of_month"] >= today]
    if upcoming:
        return min(upcoming, key=lambda p: p["day_of_month"])
    # Если в этом месяце уже все прошли — берём первый платёж следующего месяца
    return min(payments, key=lambda p: p["day_of_month"])


# ── "СКОЛЬКО МОЖНО ПОТРАТИТЬ СЕГОДНЯ" ────────────────────

def get_daily_allowance(user_id: int, balance: float, currency_rate: float) -> dict:
    now = datetime.datetime.now()
    days_left = (datetime.date(now.year + (now.month == 12), (now.month % 12) + 1, 1) - now.date()).days

    payments = get_recurring_payments(user_id)
    upcoming_total = sum(p["amount"] for p in payments if p["day_of_month"] >= now.day)

    goals = get_user_goals(user_id)
    reserved_for_goals = sum(max(0, g["target"] - g["current"]) * 0.1 for g in goals)  # резервируем 10% остатка целей

    safe_balance = max(0, balance - upcoming_total - reserved_for_goals)
    daily = safe_balance / days_left if days_left > 0 else safe_balance

    return {
        "daily_allowance": round(daily, 2),
        "days_left_in_month": days_left,
        "upcoming_payments_total": round(upcoming_total, 2),
    }


# ── УМНЫЕ ИНСАЙТЫ ─────────────────────────────────────────

def get_smart_insight(user_id: int, currency_rate: float) -> str:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT type, amount_rub, date FROM operations WHERE user_id=?", (user_id,))
    ops = [dict(r) for r in c.fetchall()]
    conn.close()

    now = datetime.datetime.now()
    this_week_start = now - datetime.timedelta(days=now.weekday())
    last_week_start = this_week_start - datetime.timedelta(days=7)

    def parse_date(d):
        try:
            return datetime.datetime.strptime(d.split(" ")[0], "%d.%m.%Y")
        except Exception:
            return None

    this_week_exp = sum(
        o["amount_rub"] for o in ops
        if o["type"] == "expense" and (dt := parse_date(o["date"])) and dt >= this_week_start
    )
    last_week_exp = sum(
        o["amount_rub"] for o in ops
        if o["type"] == "expense" and (dt := parse_date(o["date"])) and last_week_start <= dt < this_week_start
    )

    if last_week_exp == 0 and this_week_exp == 0:
        return "Начните вносить операции — Жирар подготовит для вас персональные инсайты! 🦒"
    if last_week_exp == 0:
        return f"Первая неделя с тратами в {round(this_week_exp*currency_rate)} — Жирар следит за динамикой 📊"

    diff_pct = round(((this_week_exp - last_week_exp) / last_week_exp) * 100)

    if diff_pct > 15:
        return f"⚠️ Вы тратите на {diff_pct}% больше чем на прошлой неделе. Стоит притормозить?"
    elif diff_pct < -15:
        return f"🎉 Отличная неделя — расходы на {abs(diff_pct)}% ниже обычного!"
    else:
        return "✅ Расходы держатся стабильно — продолжайте в том же духе"


# ── ЕЖЕНЕДЕЛЬНЫЙ ДАЙДЖЕСТ ─────────────────────────────────

def get_or_create_weekly_digest(user_id: int, currency_rate: float, currency: str) -> dict:
    now = datetime.datetime.now()
    week_key = now.strftime("%Y-W%W")

    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT content FROM weekly_digests WHERE account_id=? AND week_key=?", (user_id, week_key))
    existing = c.fetchone()

    if existing:
        conn.close()
        import json
        return json.loads(existing["content"])

    # Генерируем новый дайджест
    week_start = now - datetime.timedelta(days=now.weekday())
    c.execute("SELECT type, amount_rub, category, date FROM operations WHERE user_id=?", (user_id,))
    ops = [dict(r) for r in c.fetchall()]

    def parse_date(d):
        try:
            return datetime.datetime.strptime(d.split(" ")[0], "%d.%m.%Y")
        except Exception:
            return None

    week_ops = [o for o in ops if (dt := parse_date(o["date"])) and dt >= week_start]
    total_exp = sum(o["amount_rub"] for o in week_ops if o["type"] == "expense") * currency_rate
    total_inc = sum(o["amount_rub"] for o in week_ops if o["type"] == "income") * currency_rate

    cat_totals = {}
    for o in week_ops:
        if o["type"] == "expense":
            cat_totals[o["category"]] = cat_totals.get(o["category"], 0) + o["amount_rub"] * currency_rate
    top_cat = max(cat_totals.items(), key=lambda x: x[1]) if cat_totals else None

    digest = {
        "week_key": week_key,
        "total_expense": round(total_exp, 2),
        "total_income": round(total_inc, 2),
        "top_category": top_cat[0] if top_cat else None,
        "top_category_amount": round(top_cat[1], 2) if top_cat else 0,
        "transactions_count": len(week_ops),
        "currency": currency,
    }

    import json
    c.execute(
        "INSERT INTO weekly_digests (account_id, week_key, content, created_at) VALUES (?,?,?,?)",
        (user_id, week_key, json.dumps(digest), now.isoformat())
    )
    conn.commit()
    conn.close()
    return digest


# ── БЫСТРЫЙ ВВОД ОДНОЙ СТРОКОЙ ────────────────────────────

QUICK_PARSE_CATEGORIES = {
    "кофе": "Кафе", "кафе": "Кафе", "обед": "Еда", "ужин": "Еда", "завтрак": "Еда",
    "еда": "Еда", "продукты": "Еда", "такси": "Транспорт", "бензин": "Транспорт",
    "метро": "Транспорт", "автобус": "Транспорт", "аренда": "Жильё", "квартира": "Жильё",
    "зарплата": "Зарплата", "зп": "Зарплата", "фриланс": "Фриланс", "подарок": "Подарок",
    "спортзал": "Спорт", "зал": "Спорт", "кино": "Развлечения", "игры": "Развлечения",
}


def quick_parse(text: str) -> dict | None:
    """Парсит строку вида 'Кофе 150' в {category, amount, type}."""
    import re
    text = text.strip().lower()
    match = re.search(r"(-?\d+(?:[.,]\d+)?)", text)
    if not match:
        return None

    amount = float(match.group(1).replace(",", "."))
    is_income = amount < 0 or "доход" in text or "зарплата" in text or "получил" in text
    amount = abs(amount)

    words = text.replace(match.group(1), "").strip().split()
    category = "Другое"
    for word in words:
        if word in QUICK_PARSE_CATEGORIES:
            category = QUICK_PARSE_CATEGORIES[word]
            break

    if category in ("Зарплата", "Фриланс", "Подарок"):
        is_income = True

    return {
        "amount": amount,
        "category": category,
        "type": "income" if is_income else "expense",
    }


# ── SHARED GOALS & LEADERBOARD ────────────────────────────

def create_shared_goal(account_id: int, title: str, target: float) -> dict:
    import secrets
    invite_code = secrets.token_hex(4)
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO shared_goals (title, target, created_by, invite_code, created_at) VALUES (?,?,?,?,?)",
        (title, target, account_id, invite_code, datetime.datetime.now().isoformat())
    )
    goal_id = c.lastrowid
    c.execute("INSERT INTO shared_goal_members (goal_id, account_id) VALUES (?,?)", (goal_id, account_id))
    conn.commit()
    conn.close()
    return {"goal_id": goal_id, "invite_code": invite_code}


def join_shared_goal(account_id: int, invite_code: str) -> dict:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id FROM shared_goals WHERE invite_code=?", (invite_code,))
    goal = c.fetchone()
    if not goal:
        conn.close()
        raise ValueError("Копилка с этим кодом не найдена")

    c.execute("SELECT id FROM shared_goal_members WHERE goal_id=? AND account_id=?", (goal["id"], account_id))
    if c.fetchone():
        conn.close()
        return {"goal_id": goal["id"], "already_member": True}

    c.execute("INSERT INTO shared_goal_members (goal_id, account_id) VALUES (?,?)", (goal["id"], account_id))
    conn.commit()
    conn.close()
    return {"goal_id": goal["id"], "already_member": False}


def get_shared_goals_for_account(account_id: int) -> list:
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT sg.*, COUNT(sgm2.id) as member_count
        FROM shared_goals sg
        JOIN shared_goal_members sgm ON sgm.goal_id = sg.id
        LEFT JOIN shared_goal_members sgm2 ON sgm2.goal_id = sg.id
        WHERE sgm.account_id = ?
        GROUP BY sg.id
    """, (account_id,))
    result = [dict(r) for r in c.fetchall()]
    conn.close()
    return result


def deposit_shared_goal(goal_id: int, account_id: int, amount: float):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE shared_goals SET current=MIN(current+?, target) WHERE id=?", (amount, goal_id))
    c.execute(
        "UPDATE shared_goal_members SET contributed=contributed+? WHERE goal_id=? AND account_id=?",
        (amount, goal_id, account_id)
    )
    conn.commit()
    conn.close()


def get_shared_goal_members(goal_id: int) -> list:
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT sgm.contributed, a.username, a.display_name
        FROM shared_goal_members sgm
        JOIN accounts a ON a.id = sgm.account_id
        WHERE sgm.goal_id=? ORDER BY sgm.contributed DESC
    """, (goal_id,))
    result = [dict(r) for r in c.fetchall()]
    conn.close()
    return result


def get_friends_leaderboard(account_ids: list) -> list:
    """Простой лидерборд по стрику среди списка account_id (= user_id)."""
    if not account_ids:
        return []
    conn = get_conn()
    c = conn.cursor()
    placeholders = ",".join("?" * len(account_ids))
    c.execute(f"SELECT user_id, streak, xp FROM users WHERE user_id IN ({placeholders}) ORDER BY streak DESC", account_ids)
    result = [dict(r) for r in c.fetchall()]
    conn.close()
    return result
