import logging
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
from database import init_db, get_db, get_user_username, is_boss, is_temp_admin

TOKEN = "8881798459:AAGCS7jcbWIsFSBJqYdvZ0cV8fCdIpCULbU"
BOSS_ID = 8342362734

def get_all_users():
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT telegram_id, username FROM users WHERE telegram_id != ?', (BOSS_ID,))
    results = cur.fetchall()
    conn.close()
    return [dict(r) for r in results]

def get_all_temp_admins():
    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
        SELECT ta.*, u.username 
        FROM temp_admins ta
        JOIN users u ON ta.user_id = u.telegram_id
        WHERE ta.is_active = 1 AND ta.expires_at > datetime("now")
    ''')
    results = cur.fetchall()
    conn.close()
    return [dict(r) for r in results]

def get_temp_admin_permissions(user_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
        SELECT can_issue, can_create_promo
        FROM temp_admins 
        WHERE user_id = ? AND is_active = 1 AND expires_at > datetime("now")
    ''', (user_id,))
    result = cur.fetchone()
    conn.close()
    return dict(result) if result else None

def get_active_punishments(user_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT * FROM punishments WHERE user_id = ? AND is_active = 1', (user_id,))
    results = cur.fetchall()
    conn.close()
    return [dict(r) for r in results]
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    # Проверка на бан
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT is_banned FROM users WHERE telegram_id = ?', (user_id,))
    user = cur.fetchone()
    conn.close()
    
    if user and user['is_banned'] == 1:
        await update.message.reply_text(
            "🚫 ВАС ИСКЛЮЧИЛИ ИЗ КОМПАНИИ\n\nПричина: Бан\nДоступно только обжалование."
        )
        return

    # Базовое меню для всех
    kb = [
        [InlineKeyboardButton("📋 Мои наказания", callback_data="my_punishments")],
        [InlineKeyboardButton("📝 Обжаловать наказание", callback_data="appeal")],
        [InlineKeyboardButton("🎟 Активировать промокод", callback_data="promo")],
        [InlineKeyboardButton("📄 Запросить мой лог", callback_data="request_log")],
    ]
    
    # Если временный админ — добавляем админ-панель
    if is_temp_admin(user_id):
        kb.append([InlineKeyboardButton("🔑 Админ-панель", callback_data="admin_panel")])
    
    # Если BOSS — добавляем полную админ-панель
    if is_boss(user_id):
        kb.append([InlineKeyboardButton("👑 Панель Босса", callback_data="boss_panel")])
        kb.append([InlineKeyboardButton("📊 Все наказания", callback_data="all_punishments")])
        kb.append([InlineKeyboardButton("⏳ Обжалования", callback_data="appeals_list")])
        kb.append([InlineKeyboardButton("📄 Запросы логов", callback_data="log_requests_list")])
    
    await update.message.reply_text(
        f"👋 Привет, {update.effective_user.first_name}!\n\nБот для управления наказаниями.",
        reply_markup=InlineKeyboardMarkup(kb)
    )
async def my_punishments(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT * FROM punishments WHERE user_id = ? AND is_active = 1', (user_id,))
    punishments = cur.fetchall()
    conn.close()
    
    if not punishments:
        await query.edit_message_text("📋 У вас нет активных наказаний.")
        return
    
    text = "📋 ВАШИ НАКАЗАНИЯ:\n\n"
    for i, p in enumerate(punishments, 1):
        issued_by = get_user_username(p['issued_by'])
        text += f"{i}. {p['type']} | Срок: {p['duration']} | Выдал: @{issued_by}\n"
    await query.edit_message_text(text)

async def appeal_select(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT * FROM punishments WHERE user_id = ? AND is_active = 1', (user_id,))
    punishments = cur.fetchall()
    conn.close()
    
    if not punishments:
        await query.edit_message_text("📝 У вас нет активных наказаний для обжалования.")
        return
    
    kb = []
    for p in punishments:
        kb.append([InlineKeyboardButton(
            f"{p['type']} (выдал: @{get_user_username(p['issued_by'])})",
            callback_data=f"appeal_{p['id']}"
        )])
    kb.append([InlineKeyboardButton("◀️ Назад", callback_data="start")])
    await query.edit_message_text("📝 Выберите наказание для обжалования:", reply_markup=InlineKeyboardMarkup(kb))

async def appeal_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    pun_id = int(query.data.split('_')[1])
    context.user_data['appeal_punishment'] = pun_id
    await query.edit_message_text("📝 Напишите причину обжалования текстом:")

async def promo_enter(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("🎟 Введите промокод текстом:")
    context.user_data['promo_step'] = True

async def log_request(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    kb = [
        [InlineKeyboardButton("📆 За неделю", callback_data="log_7")],
        [InlineKeyboardButton("📆 За месяц", callback_data="log_30")],
        [InlineKeyboardButton("📆 Всё время", callback_data="log_0")],
        [InlineKeyboardButton("◀️ Назад", callback_data="start")],
    ]
    await query.edit_message_text("📄 Выберите период для лога:", reply_markup=InlineKeyboardMarkup(kb))

async def log_period(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    days = int(query.data.split('_')[1])
    
    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
        INSERT INTO log_requests (user_id, log_type, period_days, requested_at, status)
        VALUES (?, ?, ?, ?, 'pending')
    ''', (user_id, 'my_logs', days, datetime.now().isoformat()))
    conn.commit()
    conn.close()
    
    await query.edit_message_text("✅ Запрос отправлен! Ожидайте одобрения BOSS.")
async def boss_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    if not is_boss(user_id):
        await query.edit_message_text("⛔ Доступ запрещен.")
        return
    
    kb = [
        [InlineKeyboardButton("➕ Выдать наказание", callback_data="boss_issue")],
        [InlineKeyboardButton("👥 Временные админы", callback_data="boss_temp_admins")],
        [InlineKeyboardButton("🎫 Управление промокодами", callback_data="boss_manage_promos")],
        [InlineKeyboardButton("◀️ Назад", callback_data="start")],
    ]
    await query.edit_message_text("👑 ПАНЕЛЬ БОССА:", reply_markup=InlineKeyboardMarkup(kb))

async def boss_issue_select(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    if not is_boss(user_id):
        return
    
    users = get_all_users()
    if not users:
        await query.edit_message_text("❌ Нет доступных игроков.")
        return
    
    kb = []
    for u in users:
        kb.append([InlineKeyboardButton(f"@{u['username']}", callback_data=f"boss_issue_{u['telegram_id']}")])
    kb.append([InlineKeyboardButton("◀️ Назад", callback_data="boss_panel")])
    await query.edit_message_text("Выберите игрока:", reply_markup=InlineKeyboardMarkup(kb))

async def boss_issue_type(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    if not is_boss(user_id):
        return
    
    target = int(query.data.split('_')[2])
    if target == BOSS_ID:
        await query.edit_message_text("⛔ Невозможно наказать BOSS.")
        return
    
    context.user_data['boss_target'] = target
    kb = [
        [InlineKeyboardButton("🚬 Не курить", callback_data="boss_type_not_smoke")],
        [InlineKeyboardButton("🚶 Не идти до Влада", callback_data="boss_type_not_vlad")],
        [InlineKeyboardButton("🔨 Бан", callback_data="boss_type_ban")],
        [InlineKeyboardButton("◀️ Назад", callback_data="boss_issue_select")],
    ]
    await query.edit_message_text("Выберите тип наказания:", reply_markup=InlineKeyboardMarkup(kb))

async def boss_type_ban(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    if not is_boss(user_id):
        return
    
    target = context.user_data.get('boss_target')
    if not target:
        await query.edit_message_text("❌ Ошибка: цель не найдена.")
        return
    
    conn = get_db()
    cur = conn.cursor()
    cur.execute('UPDATE users SET is_banned = 1, ban_issued_by = ?, ban_issued_at = ? WHERE telegram_id = ?',
                (user_id, datetime.now().isoformat(), target))
    cur.execute('''
        INSERT INTO punishments (user_id, type, duration, issued_by, issued_at, is_active)
        VALUES (?, ?, ?, ?, ?, 1)
    ''', (target, 'Бан', '∞', user_id, datetime.now().isoformat()))
    conn.commit()
    conn.close()
    
    await query.edit_message_text(f"✅ Бан выдан игроку @{get_user_username(target)}!")

async def boss_type_other(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    ptype = query.data.split('_')[2]
    context.user_data['boss_type'] = ptype
    await query.edit_message_text("Введите срок (например: 3 дня, 1 день, бессрочно):")
    context.user_data['boss_step'] = 'duration'
async def boss_temp_admins(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    if not is_boss(user_id):
        return
    
    admins = get_all_temp_admins()
    text = "👥 ВРЕМЕННЫЕ АДМИНЫ:\n\n"
    if not admins:
        text += "Нет активных временных админов."
    for a in admins:
        text += f"@{a['username']} | до {a['expires_at'][:16]}\n"
    
    kb = [
        [InlineKeyboardButton("➕ Назначить", callback_data="boss_give_temp")],
        [InlineKeyboardButton("✖️ Отозвать", callback_data="boss_remove_temp")],
        [InlineKeyboardButton("◀️ Назад", callback_data="boss_panel")],
    ]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))

async def boss_give_temp(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    if not is_boss(user_id):
        return
    
    users = get_all_users()
    if not users:
        await query.edit_message_text("❌ Нет доступных игроков.")
        return
    
    kb = []
    for u in users:
        kb.append([InlineKeyboardButton(f"@{u['username']}", callback_data=f"boss_give_{u['telegram_id']}")])
    kb.append([InlineKeyboardButton("◀️ Назад", callback_data="boss_temp_admins")])
    await query.edit_message_text("Выберите игрока для назначения:", reply_markup=InlineKeyboardMarkup(kb))

async def boss_give_do(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    if not is_boss(user_id):
        return
    
    target = int(query.data.split('_')[2])
    if target == BOSS_ID:
        await query.edit_message_text("⛔ Нельзя назначить BOSS.")
        return
    
    expires = (datetime.now() + timedelta(hours=24)).isoformat()
    conn = get_db()
    cur = conn.cursor()
    
    try:
        cur.execute('''
            INSERT INTO temp_admins (user_id, issued_by, issued_at, expires_at, can_issue, can_create_promo, is_active)
            VALUES (?, ?, ?, ?, 1, 1, 1)
        ''', (target, user_id, datetime.now().isoformat(), expires))
        conn.commit()
        await query.edit_message_text(f"✅ @{get_user_username(target)} назначен временным админом на 24 часа!")
        
        try:
            await context.bot.send_message(
                chat_id=target,
                text="🔑 Вы назначены временным админом на 24 часа!\nИспользуйте /start для управления."
            )
        except Exception as e:
            print(f"Не удалось отправить уведомление: {e}")
    except Exception as e:
        print(f"Ошибка при создании: {e}")
        await query.edit_message_text("❌ Ошибка при назначении.")
    conn.close()

async def boss_remove_temp(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    if not is_boss(user_id):
        return
    
    admins = get_all_temp_admins()
    if not admins:
        await query.edit_message_text("❌ Нет активных временных админов.")
        return
    
    kb = []
    for a in admins:
        kb.append([InlineKeyboardButton(f"@{a['username']}", callback_data=f"boss_remove_{a['id']}")])
    kb.append([InlineKeyboardButton("◀️ Назад", callback_data="boss_temp_admins")])
    await query.edit_message_text("Выберите админа для отзыва:", reply_markup=InlineKeyboardMarkup(kb))

async def boss_remove_do(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    if not is_boss(user_id):
        return
    
    temp_id = int(query.data.split('_')[2])
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT user_id FROM temp_admins WHERE id = ?', (temp_id,))
    admin = cur.fetchone()
    
    if admin:
        cur.execute('UPDATE temp_admins SET is_active = 0 WHERE id = ?', (temp_id,))
        conn.commit()
        try:
            await context.bot.send_message(
                chat_id=admin['user_id'],
                text="⏰ Ваши права временного админа отозваны."
            )
        except Exception as e:
            print(f"Не удалось отправить уведомление: {e}")
        await query.edit_message_text("✅ Права отозваны!")
    conn.close()
async def boss_manage_promos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    if not is_boss(user_id):
        return
    
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT * FROM promocodes WHERE is_active = 1')
    promos = cur.fetchall()
    conn.close()
    
    text = "🎫 ПРОМОКОДЫ:\n\n"
    if not promos:
        text += "Нет активных промокодов."
    for p in promos:
        text += f"{p['code']} | {p['used_count']}/{p['max_uses']}\n"
    
    kb = [
        [InlineKeyboardButton("➕ Создать", callback_data="boss_create_promo")],
        [InlineKeyboardButton("🗑 Удалить", callback_data="boss_delete_promo")],
        [InlineKeyboardButton("◀️ Назад", callback_data="boss_panel")],
    ]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb))

async def boss_create_promo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("🎫 Введите название промокода:")
    context.user_data['promo_step'] = 'name'

async def boss_delete_promo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT id, code FROM promocodes WHERE is_active = 1')
    promos = cur.fetchall()
    conn.close()
    
    if not promos:
        await query.edit_message_text("❌ Нет промокодов для удаления.")
        return
    
    kb = []
    for p in promos:
        kb.append([InlineKeyboardButton(p['code'], callback_data=f"boss_del_{p['id']}")])
    kb.append([InlineKeyboardButton("◀️ Назад", callback_data="boss_manage_promos")])
    await query.edit_message_text("Выберите промокод для удаления:", reply_markup=InlineKeyboardMarkup(kb))

async def boss_del_do(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    promo_id = int(query.data.split('_')[2])
    
    conn = get_db()
    cur = conn.cursor()
    cur.execute('UPDATE promocodes SET is_active = 0 WHERE id = ?', (promo_id,))
    conn.commit()
    conn.close()
    await query.edit_message_text("✅ Промокод удален!")

async def boss_log_requests(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
        SELECT lr.*, u.username FROM log_requests lr
        JOIN users u ON lr.user_id = u.telegram_id
        WHERE lr.status = 'pending'
    ''')
    requests = cur.fetchall()
    conn.close()
    
    if not requests:
        await query.edit_message_text("📄 Нет ожидающих запросов логов.")
        return
    
    kb = []
    for r in requests:
        kb.append([InlineKeyboardButton(f"@{r['username']} - {r['period_days']} дней", callback_data=f"boss_log_{r['id']}")])
    kb.append([InlineKeyboardButton("◀️ Назад", callback_data="start")])
    await query.edit_message_text("Запросы логов:", reply_markup=InlineKeyboardMarkup(kb))

async def boss_log_approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    req_id = int(query.data.split('_')[2])
    
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT user_id FROM log_requests WHERE id = ?', (req_id,))
    req = cur.fetchone()
    
    if req:
        cur.execute('UPDATE log_requests SET status = "approved", resolved_by = ?, resolved_at = ? WHERE id = ?',
                    (user_id, datetime.now().isoformat(), req_id))
        conn.commit()
        try:
            await context.bot.send_message(chat_id=req['user_id'], text="✅ Ваш запрос лога одобрен!")
        except Exception as e:
            print(f"Не удалось отправить уведомление: {e}")
        await query.edit_message_text("✅ Запрос одобрен!")
    conn.close()
async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text

    # Обработка обжалования
    if context.user_data.get('appeal_punishment'):
        pun_id = context.user_data.pop('appeal_punishment')
        conn = get_db()
        cur = conn.cursor()
        cur.execute('''
            INSERT INTO appeals (punishment_id, user_id, text, status, requested_at)
            VALUES (?, ?, ?, 'pending', ?)
        ''', (pun_id, user_id, text, datetime.now().isoformat()))
        conn.commit()
        conn.close()
        await update.message.reply_text("✅ Жалоба отправлена на рассмотрение!")
        return

    # Обработка промокода
    if context.user_data.get('promo_step'):
        code = text.strip()
        conn = get_db()
        cur = conn.cursor()
        cur.execute('SELECT * FROM promocodes WHERE code = ? AND is_active = 1', (code,))
        promo = cur.fetchone()
        
        if not promo:
            await update.message.reply_text("❌ Промокод не найден или неактивен.")
            context.user_data['promo_step'] = False
            return
        
        if promo['used_count'] >= promo['max_uses']:
            await update.message.reply_text("❌ Промокод уже использован.")
            context.user_data['promo_step'] = False
            return
        
        cur.execute('SELECT * FROM punishments WHERE user_id = ? AND type = ? AND is_active = 1', 
                   (user_id, promo['punishment_type']))
        pun = cur.fetchone()
        
        if not pun:
            await update.message.reply_text(f"❌ У вас нет активного наказания типа '{promo['punishment_type']}'.")
            context.user_data['promo_step'] = False
            return
        
        if promo['action'] == 'remove':
            cur.execute('UPDATE punishments SET is_active = 0 WHERE id = ?', (pun['id'],))
            await update.message.reply_text(f"✅ Наказание '{promo['punishment_type']}' снято!")
        else:
            cur.execute('''
                UPDATE punishments SET duration = CAST(duration AS INTEGER) - ?
                WHERE id = ? AND CAST(duration AS INTEGER) > ?
            ''', (promo['action_value'], pun['id'], promo['action_value']))
            await update.message.reply_text(f"✅ Срок уменьшен на {promo['action_value']} минут!")
        
        cur.execute('UPDATE promocodes SET used_count = used_count + 1 WHERE id = ?', (promo['id'],))
        cur.execute('INSERT INTO promo_activations (promocode_id, user_id, activated_at) VALUES (?, ?, ?)',
                   (promo['id'], user_id, datetime.now().isoformat()))
        conn.commit()
        conn.close()
        context.user_data['promo_step'] = False
        return

    # Обработка срока для BOSS
    if context.user_data.get('boss_step') == 'duration':
        target = context.user_data.get('boss_target')
        ptype = context.user_data.get('boss_type')
        if not target or not ptype:
            await update.message.reply_text("❌ Ошибка: данные потеряны.")
            context.user_data['boss_step'] = None
            return
        
        conn = get_db()
        cur = conn.cursor()
        cur.execute('''
            INSERT INTO punishments (user_id, type, duration, issued_by, issued_at, is_active)
            VALUES (?, ?, ?, ?, ?, 1)
        ''', (target, ptype, text, user_id, datetime.now().isoformat()))
        conn.commit()
        conn.close()
        context.user_data['boss_step'] = None
        await update.message.reply_text(f"✅ Наказание '{ptype}' выдано на срок {text}!")

    # Обработка создания промокода
    if context.user_data.get('promo_step') == 'name':
        code = text.strip()
        context.user_data['promo_code'] = code
        await update.message.reply_text("Введите тип наказания (Бан/Не курить/Не идти до Влада):")
        context.user_data['promo_step'] = 'type'
        return

    if context.user_data.get('promo_step') == 'type':
        ptype = text
        context.user_data['promo_type'] = ptype
        await update.message.reply_text("Введите действие (remove/reduce) и значение через пробел (например: reduce 30):")
        context.user_data['promo_step'] = 'action'
        return

    if context.user_data.get('promo_step') == 'action':
        parts = text.split()
        if len(parts) != 2:
            await update.message.reply_text("❌ Введите действие и значение через пробел.")
            return
        try:
            action, value = parts[0], int(parts[1])
        except ValueError:
            await update.message.reply_text("❌ Значение должно быть числом.")
            return
        
        conn = get_db()
        cur = conn.cursor()
        cur.execute('''
            INSERT INTO promocodes (code, punishment_type, action, action_value, max_uses, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (context.user_data['promo_code'], context.user_data['promo_type'], action, value, 5, user_id, datetime.now().isoformat()))
        conn.commit()
        conn.close()
        context.user_data['promo_step'] = None
        await update.message.reply_text(f"✅ Промокод {context.user_data['promo_code']} создан!")

    else:
        await update.message.reply_text("Используйте кнопки меню.")

def main():
    init_db()
    app = Application.builder().token(TOKEN).build()
    
    # Команды
    app.add_handler(CommandHandler("start", start))
    
    # Callback-обработчики
    app.add_handler(CallbackQueryHandler(my_punishments, pattern="^my_punishments$"))
    app.add_handler(CallbackQueryHandler(appeal_select, pattern="^appeal$"))
    app.add_handler(CallbackQueryHandler(appeal_text, pattern="^appeal_"))
    app.add_handler(CallbackQueryHandler(promo_enter, pattern="^promo$"))
    app.add_handler(CallbackQueryHandler(log_request, pattern="^request_log$"))
    app.add_handler(CallbackQueryHandler(log_period, pattern="^log_"))
    app.add_handler(CallbackQueryHandler(boss_panel, pattern="^boss_panel$"))
    app.add_handler(CallbackQueryHandler(boss_issue_select, pattern="^boss_issue$"))
    app.add_handler(CallbackQueryHandler(boss_issue_type, pattern="^boss_issue_"))
    app.add_handler(CallbackQueryHandler(boss_type_ban, pattern="^boss_type_ban$"))
    app.add_handler(CallbackQueryHandler(boss_type_other, pattern="^boss_type_"))
    app.add_handler(CallbackQueryHandler(boss_temp_admins, pattern="^boss_temp_admins$"))
    app.add_handler(CallbackQueryHandler(boss_give_temp, pattern="^boss_give_temp$"))
    app.add_handler(CallbackQueryHandler(boss_give_do, pattern="^boss_give_"))
    app.add_handler(CallbackQueryHandler(boss_remove_temp, pattern="^boss_remove_temp$"))
    app.add_handler(CallbackQueryHandler(boss_remove_do, pattern="^boss_remove_"))
    app.add_handler(CallbackQueryHandler(boss_manage_promos, pattern="^boss_manage_promos$"))
    app.add_handler(CallbackQueryHandler(boss_create_promo, pattern="^boss_create_promo$"))
    app.add_handler(CallbackQueryHandler(boss_delete_promo, pattern="^boss_delete_promo$"))
    app.add_handler(CallbackQueryHandler(boss_del_do, pattern="^boss_del_"))
    app.add_handler(CallbackQueryHandler(boss_log_requests, pattern="^boss_log_requests$"))
    app.add_handler(CallbackQueryHandler(boss_log_approve, pattern="^boss_log_"))
    app.add_handler(CallbackQueryHandler(start, pattern="^start$"))
    
    # Текстовые сообщения
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))
    
    print("✅ Бот запущен!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()