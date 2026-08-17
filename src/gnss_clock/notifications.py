"""
Модуль оповещений и интерактивного Telegram-бота для мониторинга аномалий БСЧ.
"""

import os
import requests
from typing import Dict, List, Optional, Tuple
from . import config

def get_telegram_config() -> Tuple[Optional[str], Optional[str]]:
    """Возвращает токен бота и chat_id из конфигурации или переменных окружения."""
    token = config.TELEGRAM_BOT_TOKEN or os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = config.TELEGRAM_CHAT_ID or os.getenv("TELEGRAM_CHAT_ID")
    return token, chat_id


def send_telegram_alert(
    sat_id: str,
    sat_num: str = "Н/Д",
    sat_type: str = "ГЛОНАСС",
    adev_1800: float = 2.0e-13,
    risk_index: float = 0.5,
    risk_level: str = "YELLOW",
    lead_days: int = 15
) -> bool:
    """
    Отправляет форматированное сообщение-карточку о деградации БСЧ в Telegram-чат.
    """
    token, chat_id = get_telegram_config()
    if not token or not chat_id:
        return False

    # Фильтрация: отправляем Telegram-алерты только по спутникам ГЛОНАСС (R01-R28)
    if not sat_id.startswith("R"):
        return False

    emoji_level = {
        "YELLOW": "🟡 ПОВЫШЕННЫЙ МОНИТОРИНГ",
        "ORANGE": "🟠 ПРЕДУПРЕЖДЕНИЕ О ДЕГРАДАЦИИ",
        "RED": "🔴 КРИТИЧЕСКАЯ УГРОЗА СБОЯ БСЧ"
    }.get(risk_level, risk_level)

    recommendation = (
        "<b>Предиктивный перевод КА в резерв (HLT=1)</b> до наступления срыва частоты." 
        if risk_level == "RED" else 
        "Увеличение частоты закладок ЭВП и контроль Allan Variance."
    )

    message = (
        f"🚨 <b>ГНСС БСЧ ALERT: {emoji_level}</b>\n\n"
        f"🛰️ <b>Спутник:</b> {sat_id} (№ {sat_num}, {sat_type})\n"
        f"⚠️ <b>Composite Risk Index:</b> <code>{risk_index:.3f}</code> / 1.000\n"
        f"📈 <b>Allan Deviation (1800s):</b> <code>{adev_1800:.2e}</code> (Норма ~2.5e-13)\n"
        f"⏳ <b>Оценка заблаговременности:</b> до {lead_days} суток\n\n"
        f"💡 <b>Рекомендация оператору:</b>\n{recommendation}\n\n"
        f"🌐 <i>Мониторинг ГЛОНАСС-ИАЦ / GNSS Clock Predictor</i>"
    )

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "HTML"
    }

    try:
        resp = requests.post(url, json=payload, timeout=5)
        return resp.status_code == 200
    except Exception as e:
        print(f"[Telegram Alert Error] {e}")
        return False


def handle_telegram_command(command_text: str, sat_risk_matrix: List[Dict]) -> str:
    """
    Обработчик интерактивных команд бота (/start, /status R11, /risk_matrix, /alerts).
    """
    cmd = command_text.strip().lower()

    if cmd in ["/start", "/help"]:
        return (
            "🤖 <b>ГНСС БСЧ Монитор Бот</b>\n\n"
            "Доступные команды:\n"
            "• <code>/risk_matrix</code> — Текущая матрица рисков группировки\n"
            "• <code>/status R11</code> — Детальный статус спутника в слоте R11\n"
            "• <code>/alerts</code> — Список аппаратов в зонах ORANGE / RED\n"
        )

    if cmd == "/risk_matrix":
        if not sat_risk_matrix:
            return "ℹ️ Матрица рисков пока не рассчитана. Запустите ETL."
        
        lines = ["📊 <b>Матрица рисков БСЧ ГЛОНАСС:</b>\n"]
        for sat in sat_risk_matrix[:10]: # Топ-10 по риску
            icon = "🔴" if sat['risk_level'] == "RED" else "🟠" if sat['risk_level'] == "ORANGE" else "🟡" if sat['risk_level'] == "YELLOW" else "🟢"
            lines.append(f"{icon} <b>{sat['sat_id']}</b> (№{sat.get('sat_num','?')}) — Risk: <code>{sat['risk_index']:.3f}</code>")
        return "\n".join(lines)

    if cmd == "/alerts":
        high_risk = [s for s in sat_risk_matrix if s.get('risk_level') in ["ORANGE", "RED"]]
        if not high_risk:
            return "✅ <b>Аномалий не обнаружено. Все БСЧ работают в номинальном режиме.</b>"
        
        lines = ["⚠️ <b>Аппараты в зоне риска:</b>\n"]
        for sat in high_risk:
            icon = "🔴" if sat['risk_level'] == "RED" else "🟠"
            lines.append(f"{icon} <b>{sat['sat_id']}</b> — Risk Index: <code>{sat['risk_index']:.3f}</code> (ADEV: {sat.get('adev_1800', 0):.2e})")
        return "\n".join(lines)

    if cmd.startswith("/status"):
        parts = command_text.strip().split()
        if len(parts) < 2:
            return "⚠️ Укажите слот спутника. Пример: <code>/status R11</code>"
        target_sat = parts[1].upper()
        
        sat_data = next((s for s in sat_risk_matrix if s['sat_id'] == target_sat), None)
        if not sat_data:
            return f"❌ Спутник <b>{target_sat}</b> не найден в актуальном срезке данных."
        
        icon = "🔴" if sat_data['risk_level'] == "RED" else "🟠" if sat_data['risk_level'] == "ORANGE" else "🟡" if sat_data['risk_level'] == "YELLOW" else "🟢"
        return (
            f"{icon} <b>Статус БСЧ {target_sat}:</b>\n\n"
            f"• Тип КА: {sat_data.get('sat_type', 'ГЛОНАСС')}\n"
            f"• Номер КА: №{sat_data.get('sat_num', '?')}\n"
            f"• Risk Index: <code>{sat_data['risk_index']:.3f}</code>\n"
            f"• Allan Deviation: <code>{sat_data.get('adev_1800', 0):.2e}</code>\n"
            f"• Статус: <b>{sat_data['risk_level']}</b>\n"
        )

    return "❓ Неизвестная команда. Введите <code>/help</code> для списка команд."
