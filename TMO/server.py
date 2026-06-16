# server.py
import os, requests
from fastapi import FastAPI, Query, Request, Response, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dotenv import load_dotenv

from database import *
from auth import (
    init_auth_tables, register, login, create_session, get_current_account,
    set_session_cookie, clear_session_cookie, delete_session
)
from security import check_rate_limit, APP_ENV
from scheduler import start_scheduler

load_dotenv()
DEV_SECRET = os.getenv("DEV_SECRET", "")
ANTHROPIC_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "*").split(",")

app = FastAPI(title="Sir Gerard Finance 2026")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()
init_extra_tables()
init_auth_tables()
start_scheduler()


def rl(request: Request):
    check_rate_limit(request)


def get_rates():
    r = {"RUB": 1.0, "USD": 0.011, "EUR": 0.010, "BYN": 0.035}
    try:
        res = requests.get("https://open.er-api.com/v6/latest/RUB", timeout=2).json()
        if res.get("result") == "success":
            r = res["rates"]
            r.setdefault("BYN", 0.035)
    except Exception:
        pass
    return r


# ── MODELS ────────────────────────────────────────────────

class RegisterModel(BaseModel):
    username: str
    password: str
    display_name: str = ""

class LoginModel(BaseModel):
    username: str
    password: str

class TxModel(BaseModel):
    type: str; amount: float; currency: str; category: str

class SettingsModel(BaseModel):
    lang: str; currency: str; theme: str

class OnboardingModel(BaseModel):
    currency: str

class GoalModel(BaseModel):
    title: str; target: float

class DepositModel(BaseModel):
    goal_id: int; amount: float

class CatModel(BaseModel):
    type: str; name: str

class FeedbackModel(BaseModel):
    text: str

class DevModel(BaseModel):
    code: str

class SkinModel(BaseModel):
    skin: str

class DelOpModel(BaseModel):
    op_id: int

class DelCatModel(BaseModel):
    cat_id: int

class AIModel(BaseModel):
    message: str

class RecurringModel(BaseModel):
    title: str; amount: float; currency: str; day_of_month: int; category: str

class QuickAddModel(BaseModel):
    text: str

class SharedGoalModel(BaseModel):
    title: str; target: float

class JoinSharedModel(BaseModel):
    invite_code: str

class SharedDepositModel(BaseModel):
    goal_id: int; amount: float


# ── AUTH ──────────────────────────────────────────────────

@app.post("/api/auth/register", dependencies=[Depends(rl)])
def auth_register(data: RegisterModel, response: Response):
    result = register(data.username, data.password, data.display_name)
    token = create_session(result["account_id"])
    set_session_cookie(response, token)
    get_or_create_user(result["account_id"])
    return {"success": True, "username": result["username"]}


@app.post("/api/auth/login", dependencies=[Depends(rl)])
def auth_login(data: LoginModel, response: Response):
    result = login(data.username, data.password)
    token = create_session(result["account_id"])
    set_session_cookie(response, token)
    get_or_create_user(result["account_id"])
    return {"success": True, "username": result["username"]}


@app.post("/api/auth/logout")
def auth_logout(request: Request, response: Response):
    token = request.cookies.get("session_token")
    if token:
        delete_session(token)
    clear_session_cookie(response)
    return {"success": True}


@app.get("/api/auth/me")
def auth_me(request: Request):
    try:
        account = get_current_account(request)
        return {"authenticated": True, "username": account["username"], "user_id": account["id"]}
    except HTTPException:
        return {"authenticated": False}


# ── DASHBOARD ─────────────────────────────────────────────

@app.get("/api/init", dependencies=[Depends(rl)])
def get_dashboard(request: Request):
    account = get_current_account(request)
    user_id = account["id"]

    user = get_or_create_user(user_id)
    ops = get_user_operations(user_id)
    goals = get_user_goals(user_id)
    cats = get_custom_categories(user_id)
    achs = get_user_achievements(user_id)
    rates = get_rates()
    ur = rates.get(user["currency"], 1.0)

    total_inc = sum(o["amount_rub"] for o in ops if o["type"] == "income")
    total_exp = sum(o["amount_rub"] for o in ops if o["type"] == "expense")
    balance = (total_inc - total_exp) * ur

    cat_data = {}
    for o in ops:
        if o["type"] == "expense":
            cat_data[o["category"]] = cat_data.get(o["category"], 0) + o["amount_rub"] * ur

    level, xp_cur, xp_need = get_level_from_xp(user["xp"])
    analytics = get_analytics(user_id, ur)
    insight = get_smart_insight(user_id, ur)
    allowance = get_daily_allowance(user_id, balance, ur)
    recurring = get_recurring_payments(user_id)
    upcoming = get_upcoming_payment(user_id)
    shared_goals = get_shared_goals_for_account(user_id)

    return {
        **user,
        "username": account["username"],
        "has_premium": bool(user["premium_reports_purchased"]),
        "balance": round(balance, 2),
        "total_income": round(total_inc * ur, 2),
        "total_expense": round(total_exp * ur, 2),
        "level": level, "xp_current": xp_cur, "xp_needed": xp_need,
        "history": ops, "custom_categories": cats, "goals": goals,
        "chart_data": [{"category": k, "amount": round(v, 2)} for k, v in cat_data.items()],
        "achievements": achs,
        "analytics": analytics,
        "smart_insight": insight,
        "daily_allowance": allowance,
        "recurring_payments": recurring,
        "upcoming_payment": upcoming,
        "shared_goals": shared_goals,
    }


@app.post("/api/onboarding/complete", dependencies=[Depends(rl)])
def finish_onboarding(data: OnboardingModel, request: Request):
    account = get_current_account(request)
    complete_onboarding(account["id"], data.currency)
    return {"success": True}


@app.post("/api/save-settings", dependencies=[Depends(rl)])
def save_settings(data: SettingsModel, request: Request):
    account = get_current_account(request)
    update_user_settings(account["id"], data.lang, data.currency, data.theme)
    return {"success": True}


@app.post("/api/add", dependencies=[Depends(rl)])
def add_tx(data: TxModel, request: Request):
    account = get_current_account(request)
    if data.amount <= 0:
        raise HTTPException(400, "Сумма должна быть больше нуля")
    if data.type not in ("income", "expense"):
        raise HTTPException(400, "Неверный тип")
    rates = get_rates()
    amount_rub = data.amount / rates.get(data.currency, 1.0)
    tx_result = add_transaction(account["id"], data.type, data.amount, data.currency, amount_rub, data.category)
    new_ach = check_and_grant_achievements(account["id"])
    return {"success": True, **tx_result, "new_achievements": new_ach}


@app.post("/api/quick-add", dependencies=[Depends(rl)])
def quick_add(data: QuickAddModel, request: Request):
    account = get_current_account(request)
    parsed = quick_parse(data.text)
    if not parsed:
        raise HTTPException(400, "Не удалось распознать сумму. Формат: 'Кофе 150'")
    user = get_or_create_user(account["id"])
    rates = get_rates()
    amount_rub = parsed["amount"] / rates.get(user["currency"], 1.0)
    tx_result = add_transaction(account["id"], parsed["type"], parsed["amount"], user["currency"], amount_rub, parsed["category"])
    new_ach = check_and_grant_achievements(account["id"])
    return {"success": True, "parsed": parsed, **tx_result, "new_achievements": new_ach}


@app.post("/api/delete-operation", dependencies=[Depends(rl)])
def remove_op(data: DelOpModel, request: Request):
    account = get_current_account(request)
    delete_operation(data.op_id, account["id"])
    return {"success": True}


@app.post("/api/streak-action", dependencies=[Depends(rl)])
def streak_act(data: dict, request: Request):
    account = get_current_account(request)
    res = process_streak_action(account["id"], data.get("type"))
    new_ach = check_and_grant_achievements(account["id"])
    return {**res, "new_achievements": new_ach}


@app.post("/api/goal/add", dependencies=[Depends(rl)])
def create_goal(data: GoalModel, request: Request):
    account = get_current_account(request)
    add_goal(account["id"], data.title, data.target)
    new_ach = check_and_grant_achievements(account["id"])
    return {"success": True, "new_achievements": new_ach}


@app.post("/api/goal/deposit", dependencies=[Depends(rl)])
def goal_dep(data: DepositModel, request: Request):
    get_current_account(request)
    deposit_goal(data.goal_id, data.amount)
    return {"success": True}


@app.post("/api/categories/add", dependencies=[Depends(rl)])
def add_cat(data: CatModel, request: Request):
    account = get_current_account(request)
    add_custom_category(account["id"], data.type, data.name)
    return {"success": True}


@app.post("/api/categories/delete", dependencies=[Depends(rl)])
def del_cat(data: DelCatModel, request: Request):
    account = get_current_account(request)
    delete_custom_category(data.cat_id, account["id"])
    return {"success": True}


@app.post("/api/lootbox/open", dependencies=[Depends(rl)])
def lootbox(request: Request):
    account = get_current_account(request)
    res = open_lootbox(account["id"])
    new_ach = check_and_grant_achievements(account["id"])
    return {"success": True, **res, "new_achievements": new_ach}


@app.post("/api/skin/select", dependencies=[Depends(rl)])
def skin_sel(data: SkinModel, request: Request):
    account = get_current_account(request)
    select_skin(account["id"], data.skin)
    return {"success": True}


@app.post("/api/feedback", dependencies=[Depends(rl)])
def feedback(data: FeedbackModel, request: Request):
    account = get_current_account(request)
    if not data.text or len(data.text.strip()) < 3:
        raise HTTPException(400, "Слишком короткий отзыв")
    save_feedback(account["id"], data.text.strip())
    return {"success": True}


# ── RECURRING PAYMENTS ────────────────────────────────────

@app.post("/api/recurring/add", dependencies=[Depends(rl)])
def add_recurring(data: RecurringModel, request: Request):
    account = get_current_account(request)
    if not (1 <= data.day_of_month <= 31):
        raise HTTPException(400, "День месяца от 1 до 31")
    add_recurring_payment(account["id"], data.title, data.amount, data.currency, data.day_of_month, data.category)
    return {"success": True}


@app.post("/api/recurring/delete", dependencies=[Depends(rl)])
def del_recurring(data: DelOpModel, request: Request):
    account = get_current_account(request)
    delete_recurring_payment(data.op_id, account["id"])
    return {"success": True}


# ── WEEKLY DIGEST ─────────────────────────────────────────

@app.get("/api/digest", dependencies=[Depends(rl)])
def weekly_digest(request: Request):
    account = get_current_account(request)
    user = get_or_create_user(account["id"])
    rates = get_rates()
    ur = rates.get(user["currency"], 1.0)
    digest = get_or_create_weekly_digest(account["id"], ur, user["currency"])
    return {"success": True, "digest": digest}


# ── SHARED GOALS ──────────────────────────────────────────

@app.post("/api/shared-goal/create", dependencies=[Depends(rl)])
def create_shared(data: SharedGoalModel, request: Request):
    account = get_current_account(request)
    result = create_shared_goal(account["id"], data.title, data.target)
    return {"success": True, **result}


@app.post("/api/shared-goal/join", dependencies=[Depends(rl)])
def join_shared(data: JoinSharedModel, request: Request):
    account = get_current_account(request)
    try:
        result = join_shared_goal(account["id"], data.invite_code)
    except ValueError as e:
        raise HTTPException(404, str(e))
    return {"success": True, **result}


@app.post("/api/shared-goal/deposit", dependencies=[Depends(rl)])
def deposit_shared(data: SharedDepositModel, request: Request):
    account = get_current_account(request)
    deposit_shared_goal(data.goal_id, account["id"], data.amount)
    return {"success": True}


@app.get("/api/shared-goal/{goal_id}/members", dependencies=[Depends(rl)])
def shared_members(goal_id: int, request: Request):
    get_current_account(request)
    return {"members": get_shared_goal_members(goal_id)}


# ── AI ADVISOR ────────────────────────────────────────────

@app.post("/api/ai-advice", dependencies=[Depends(rl)])
async def ai_advice(data: AIModel, request: Request):
    account = get_current_account(request)
    if not ANTHROPIC_KEY:
        return {"success": False, "reply": "ИИ-советник требует настройки API ключа Anthropic на сервере."}
    import anthropic
    user = get_or_create_user(account["id"])
    ops = get_user_operations(account["id"])
    rates = get_rates()
    ur = rates.get(user["currency"], 1.0)
    total_inc = round(sum(o["amount_rub"] for o in ops if o["type"] == "income") * ur, 2)
    total_exp = round(sum(o["amount_rub"] for o in ops if o["type"] == "expense") * ur, 2)
    cat_summary = {}
    for o in ops[:50]:
        if o["type"] == "expense":
            cat_summary[o["category"]] = cat_summary.get(o["category"], 0) + o["amount_rub"] * ur
    top_cats = sorted(cat_summary.items(), key=lambda x: -x[1])[:5]
    ctx = f"""Ты — Сэр Жирар, остроумный финансовый советник-жираф с безупречными манерами.
Отвечай кратко (2-4 предложения), с лёгким юмором, по делу, на русском языке.
Данные пользователя: валюта {user['currency']}, доходы {total_inc}, расходы {total_exp}, стрик {user['streak']} дней.
Топ расходов: {dict(top_cats)}. Уровень {user['xp']} XP."""
    try:
        client = anthropic.Anthropic(api_key=ANTHROPIC_KEY)
        msg = client.messages.create(
            model="claude-haiku-4-5-20251001", max_tokens=300,
            system=ctx,
            messages=[{"role": "user", "content": data.message}]
        )
        return {"success": True, "reply": msg.content[0].text}
    except Exception as e:
        return {"success": False, "reply": f"Жирар задумался... ({str(e)[:60]})"}


# ── DEV ───────────────────────────────────────────────────

@app.post("/api/dev-unlock")
def dev_endpoint(data: DevModel, request: Request):
    if APP_ENV != "development":
        raise HTTPException(404)
    account = get_current_account(request)
    if not DEV_SECRET or data.code != DEV_SECRET:
        raise HTTPException(403, "Неверный код")
    dev_unlock(account["id"])
    return {"success": True, "msg": "👑 Режим разработчика активирован!"}


# ── STATIC ────────────────────────────────────────────────

app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
