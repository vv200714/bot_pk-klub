import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
import sqlite3
import datetime
from datetime import timedelta
import json
import os


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


BOT_TOKEN = "7966325522:AAFSMMAAdWpxFpKt5UKKOWV3rsC4LffNuJ8"


bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)



class BookingStates(StatesGroup):
    choosing_date = State()
    choosing_time = State()
    choosing_duration = State()
    choosing_pc_type = State()
    confirming_booking = State()


class FeedbackStates(StatesGroup):
    waiting_for_feedback = State()


class ClanStates(StatesGroup):
    creating_clan = State()
    joining_clan = State()


class ProfileStates(StatesGroup):
    editing_profile = State()



class Database:

    def __init__(self):
        self.conn = sqlite3.connect('nicotin_club.db', check_same_thread=False)
        self.create_tables()

    def create_tables(self):
        cursor = self.conn.cursor()

        # Пользователи
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                phone TEXT,
                loyalty_points INTEGER DEFAULT 0,
                total_hours INTEGER DEFAULT 0,
                status TEXT DEFAULT 'Новичок',
                registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                referral_code TEXT UNIQUE,
                referred_by INTEGER
            )
        ''')

        # Бронирования
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                booking_date TEXT,
                booking_time TEXT,
                duration INTEGER,
                pc_type TEXT,
                price REAL,
                status TEXT DEFAULT 'active',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')

        # Мероприятия
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                event_date TEXT,
                event_time TEXT,
                description TEXT,
                event_type TEXT,
                price REAL DEFAULT 0,
                max_participants INTEGER,
                current_participants INTEGER DEFAULT 0
            )
        ''')


        cursor.execute('''
            CREATE TABLE IF NOT EXISTS clans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE,
                description TEXT,
                leader_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                member_count INTEGER DEFAULT 1,
                FOREIGN KEY (leader_id) REFERENCES users (user_id)
            )
        ''')


        cursor.execute('''
            CREATE TABLE IF NOT EXISTS clan_members (
                clan_id INTEGER,
                user_id INTEGER,
                role TEXT DEFAULT 'member',
                joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (clan_id, user_id),
                FOREIGN KEY (clan_id) REFERENCES clans (id),
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')


        cursor.execute('''
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                event_id INTEGER,
                rating INTEGER,
                comment TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')


        cursor.execute('''
            CREATE TABLE IF NOT EXISTS challenges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                description TEXT,
                reward_points INTEGER,
                start_date TEXT,
                end_date TEXT,
                is_active BOOLEAN DEFAULT TRUE
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS user_challenges (
                user_id INTEGER,
                challenge_id INTEGER,
                progress INTEGER DEFAULT 0,
                completed BOOLEAN DEFAULT FALSE,
                completed_at TIMESTAMP,
                PRIMARY KEY (user_id, challenge_id)
            )
        ''')

        self.conn.commit()

    def add_user(self, user_id, username, first_name, last_name):
        cursor = self.conn.cursor()
        referral_code = f"REF{user_id}"
        try:
            cursor.execute('''
                INSERT OR IGNORE INTO users (user_id, username, first_name, last_name, referral_code)
                VALUES (?, ?, ?, ?, ?)
            ''', (user_id, username, first_name, last_name, referral_code))
            self.conn.commit()
        except sqlite3.Error as e:
            logger.error(f"Error adding user: {e}")

    def get_user(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
        return cursor.fetchone()

    def update_loyalty_points(self, user_id, points):
        cursor = self.conn.cursor()
        cursor.execute('''
            UPDATE users SET loyalty_points = loyalty_points + ? WHERE user_id = ?
        ''', (points, user_id))
        self.conn.commit()



db = Database()


# Клавиатуры
def get_main_keyboard():
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📅 Запись на сеанс"), KeyboardButton(text="💰 Цены")],
            [KeyboardButton(text="📅 Расписание"), KeyboardButton(text="🎯 Бонусы")],
            [KeyboardButton(text="🎮 Мероприятия"), KeyboardButton(text="👤 Профиль")],
            [KeyboardButton(text="👥 Кланы"), KeyboardButton(text="🎪 Игры")],
            [KeyboardButton(text="🆘 Поддержка"), KeyboardButton(text="📊 Статистика")],
            [KeyboardButton(text="🎁 Спецпредложения"), KeyboardButton(text="🤝 Найти напарника")]
        ],
        resize_keyboard=True
    )
    return keyboard


def get_booking_keyboard():
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🖥️ Стандарт", callback_data="pc_standard")],
            [InlineKeyboardButton(text="🎮 Премиум", callback_data="pc_premium")],
            [InlineKeyboardButton(text="💎 VIP", callback_data="pc_vip")]
        ]
    )
    return keyboard


def get_events_keyboard():
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🏆 Турниры", callback_data="events_tournaments")],
            [InlineKeyboardButton(text="👨‍💻 Встречи", callback_data="events_meetings")],
            [InlineKeyboardButton(text="🎓 Курсы", callback_data="events_courses")],
            [InlineKeyboardButton(text="🎉 События", callback_data="events_parties")]
        ]
    )
    return keyboard


# Обработчики команд
@dp.message(Command("start"))
async def cmd_start(message: Message):
    user_id = message.from_user.id
    username = message.from_user.username
    first_name = message.from_user.first_name
    last_name = message.from_user.last_name or ""

    db.add_user(user_id, username, first_name, last_name)

    welcome_text = """
🎮 Добро пожаловать в Nicotin PC Club! 🎮

Здесь вы можете:
• Забронировать компьютер 🖥️
• Узнать актуальные цены 💰
• Посмотреть расписание мероприятий 📅
• Участвовать в турнирах 🏆
• Зарабатывать бонусы 🎯
• Создавать кланы 👥
• Участвовать в челленджах 🎪

Выберите нужный раздел в меню ниже 👇
    """

    await message.answer(welcome_text, reply_markup=get_main_keyboard())


@dp.message(F.text == "💰 Цены")
async def show_prices(message: Message):
    prices_text = """
💎 Цены Nicotin PC Club:

🖥️ Стандартный компьютер:
• 1 час - 150 руб.
• 3 часа - 400 руб. (экономия 50 руб.)
• 5 часов - 600 руб. (экономия 150 руб.)

🎮 Премиум компьютер (RTX 4070, i7):
• 1 час - 250 руб.
• 3 часа - 650 руб. (экономия 100 руб.)
• 5 часов - 950 руб. (экономия 300 руб.)

💎 VIP компьютер (RTX 4090, i9):
• 1 час - 350 руб.
• 3 часа - 900 руб. (экономия 150 руб.)
• 5 часов - 1300 руб. (экономия 450 руб.)

🎓 Специальные предложения:
• Студенты: скидка 15% (при предъявлении студенческого)
• Школьники: скидка 20% (с 14:00 до 17:00 в будни)
• Ночной пакет (00:00-08:00): 800 руб.

🏆 Пакеты лояльности:
• 10 часов - 1200 руб.
• 20 часов - 2200 руб.
• 50 часов - 5000 руб.

💫 Бонус: за каждого приведенного друга - 2 часа в подарок!
    """
    await message.answer(prices_text)


@dp.message(F.text == "📅 Запись на сеанс")
async def start_booking(message: Message, state: FSMContext):
    await message.answer("Выберите тип компьютера:", reply_markup=get_booking_keyboard())
    await state.set_state(BookingStates.choosing_pc_type)


@dp.callback_query(F.data.startswith("pc_"))
async def process_pc_type(callback: types.CallbackQuery, state: FSMContext):
    pc_type = callback.data.split("_")[1]
    await state.update_data(pc_type=pc_type)

    # Генерируем доступные даты (сегодня + 7 дней)
    dates_keyboard = InlineKeyboardMarkup(row_width=3)
    today = datetime.datetime.now()
    for i in range(7):
        date = today + timedelta(days=i)
        date_str = date.strftime("%d.%m.%Y")
        dates_keyboard.insert(InlineKeyboardButton(text=date_str, callback_data=f"date_{date_str}"))

    await callback.message.edit_text(
        f"Выбран тип: {pc_type}\nТеперь выберите дату:",
        reply_markup=dates_keyboard
    )
    await state.set_state(BookingStates.choosing_date)


@dp.callback_query(F.data.startswith("date_"))
async def process_date(callback: types.CallbackQuery, state: FSMContext):
    date = callback.data.split("_")[1]
    await state.update_data(booking_date=date)

    # Генерируем доступное время
    times_keyboard = InlineKeyboardMarkup(row_width=4)
    for hour in range(10, 24):  # с 10:00 до 23:00
        for minute in ['00', '30']:
            time_str = f"{hour:02d}:{minute}"
            times_keyboard.insert(InlineKeyboardButton(text=time_str, callback_data=f"time_{time_str}"))

    await callback.message.edit_text(
        f"Дата: {date}\nВыберите время начала:",
        reply_markup=times_keyboard
    )
    await state.set_state(BookingStates.choosing_time)


@dp.callback_query(F.data.startswith("time_"))
async def process_time(callback: types.CallbackQuery, state: FSMContext):
    time = callback.data.split("_")[1]
    await state.update_data(booking_time=time)

    durations_keyboard = InlineKeyboardMarkup(row_width=3)
    durations = [1, 2, 3, 4, 5, 6]
    for duration in durations:
        durations_keyboard.insert(InlineKeyboardButton(text=f"{duration} ч", callback_data=f"duration_{duration}"))

    await callback.message.edit_text(
        f"Время: {time}\nВыберите продолжительность:",
        reply_markup=durations_keyboard
    )
    await state.set_state(BookingStates.choosing_duration)


@dp.callback_query(F.data.startswith("duration_"))
async def process_duration(callback: types.CallbackQuery, state: FSMContext):
    duration = int(callback.data.split("_")[1])
    await state.update_data(duration=duration)

    data = await state.get_data()

    # Расчет цены
    price_rates = {
        'standard': 150,
        'premium': 250,
        'vip': 350
    }

    base_price = price_rates.get(data['pc_type'], 150)
    total_price = base_price * duration

    # Применяем скидки за длительность
    if duration >= 5:
        total_price *= 0.8  # 20% скидка
    elif duration >= 3:
        total_price *= 0.85  # 15% скидка

    booking_text = f"""
📋 Детали бронирования:

💻 Тип компьютера: {data['pc_type']}
📅 Дата: {data['booking_date']}
⏰ Время: {data['booking_time']}
⏱️ Продолжительность: {duration} часов
💰 Стоимость: {total_price:.0f} руб.

Подтверждаете бронирование?
    """

    confirm_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_booking"),
                InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_booking")
            ]
        ]
    )

    await callback.message.edit_text(booking_text, reply_markup=confirm_keyboard)
    await state.update_data(price=total_price)
    await state.set_state(BookingStates.confirming_booking)


@dp.callback_query(F.data == "confirm_booking")
async def confirm_booking(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    user_id = callback.from_user.id

    # Сохраняем бронирование в БД
    cursor = db.conn.cursor()
    cursor.execute('''
        INSERT INTO bookings (user_id, booking_date, booking_time, duration, pc_type, price)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (user_id, data['booking_date'], data['booking_time'], data['duration'], data['pc_type'], data['price']))
    db.conn.commit()

    # Начисляем бонусные баллы
    db.update_loyalty_points(user_id, data['duration'] * 10)

    await callback.message.edit_text(
        f"🎉 Бронирование подтверждено!\n\n"
        f"Ваш сеанс: {data['booking_date']} в {data['booking_time']}\n"
        f"Продолжительность: {data['duration']} часов\n"
        f"Стоимость: {data['price']:.0f} руб.\n\n"
        f"💫 Начислено {data['duration'] * 10} бонусных баллов!"
    )
    await state.clear()


@dp.message(F.text == "🎯 Бонусы")
async def show_loyalty(message: Message):
    user = db.get_user(message.from_user.id)
    if user:
        loyalty_text = f"""
🎯 Программа лояльности

Ваши бонусные баллы: {user[5]} 🪙
Всего часов в клубе: {user[6]} ⏱️
Статус: {user[7]} 🏆

Как заработать баллы:
• 1 час игры = 10 баллов
• Участие в турнире = 50 баллов
• Приведение друга = 100 баллов
• Публикация контента = 30 баллов
• Завершение челленджей = до 200 баллов

Награды:
• 100 баллов = 1 час бесплатно
• 500 баллов = мерч клуба
• 1000 баллов = игровая периферия
• 2000 баллов = VIP статус

Ваш реферальный код: {user[9]}
Приводите друзей и получайте бонусы!
        """
        await message.answer(loyalty_text)


@dp.message(F.text == "🎮 Мероприятия")
async def show_events(message: Message):
    events_text = """
🎮 Ближайшие мероприятия:

🏆 Турниры:
• CS2 Championship - 11.10.2025, 19:00 (призовой фонд 10,000 руб.)
• Dota 2 Battle - 18.10.2025, 18:00
• Valorant Showdown - 25.10.2025, 20:00

👨‍💻 Встречи:
• Встреча с стримером - 12.10.2025, 17:00
• Мастер-класс по стримингу - 19.10.2025, 16:00
• Q&A с разработчиком - 26.10.2025, 19:00

🎓 Курсы:
• Основы стриминга - каждую среду, 16:00
• Создание контента - каждый четверг, 17:00
• Монтаж видео - каждую пятницу, 15:00

🎉 События:
• Кибер-вечеринка - 01.11.2025, 22:00
• LAN-пати - 08.12.2025, 15:00

Для регистрации на мероприятие напишите @nicotin_events
    """
    await message.answer(events_text, reply_markup=get_events_keyboard())


@dp.message(F.text == "👤 Профиль")
async def show_profile(message: Message):
    user = db.get_user(message.from_user.id)
    if user:
        profile_text = f"""
👤 Ваш профиль

Имя: {user[2]} {user[3]}
Username: @{user[1] if user[1] else 'не указан'}
Баллы лояльности: {user[5]} 🪙
Всего часов: {user[6]} ⏱️
Статус: {user[7]} 🏆
В клубе с: {user[8][:10]}

📊 Статистика:
• Участий в турнирах: 0
• Друзей приведено: 0
• Челленджей пройдено: 0

🎯 Достижения: [в разработке]
        """
        await message.answer(profile_text)


@dp.message(F.text == "👥 Кланы")
async def show_clans(message: Message):
    clans_text = """
👥 Игровые кланы

Создайте свой клан или присоединитесь к существующему!

Возможности:
• Создание клана (мин. 3 человека)
• Участие в клановых войнах
• Рейтинг кланов
• Призовые фонды для топ-кланов
• Организация внутренних турниров

Доступные команды:
/create_clan - создать клан
/join_clan - присоединиться к клану
/clan_info - информация о клане

Топ-3 клана месяца получают бонусы! 🏆
        """
    await message.answer(clans_text)


@dp.message(F.text == "🎪 Игры")
async def show_games(message: Message):
    games_text = """
🎪 Игры и развлечения

🎯 Ежедневные челленджи:
• Headshot Master - 50 хедшотов за сеанс
• Speed Runner - пройти уровень за рекордное время
• Quest Hunter - выполнить все задания дня

📝 Викторины:
• Знание игровой вселенной
• История киберспорта
• Технические вопросы

📊 Опросы и голосования:
• Выбор игры месяца
• Голосование за новые компьютеры
• Опросы по мероприятиям

🏆 Награды за участие:
• Бонусные баллы
• Бесплатные часы
• Эксклюзивный мерч

Напишите /daily_challenge для получения сегодняшнего задания!
        """
    await message.answer(games_text)


@dp.message(F.text == "🆘 Поддержка")
async def show_support(message: Message):
    support_text = """
🆘 Поддержка и обратная связь

По всем вопросам обращайтесь:
• Администратор: @nicotin_Tver
• Техподдержка: @nicotin_tech
• Мероприятия: @nicotin_events

📞 Телефон: +7 ХХХ ХХХ ХХ ХХ
📍 Адрес: [г.Тверь Улица Жигарева, 13]

🕒 Часы работы:
Пн-Пт: 10:00 - 02:00
Сб-Вс: 10:00 - 10:00

Для экстренной связи используйте телефон администратора.
        """
    await message.answer(support_text)


@dp.message(F.text == "📊 Статистика")
async def show_statistics(message: Message):
    stats_text = """
📊 Статистика клуба

👥 Активных игроков: 150+
🕒 Всего сыграно часов: 15,000+
🏆 Проведено турниров: 25+
⭐ Средний рейтинг: 4.8/5

🏆 Топ игроков месяца:
1. @player1 - 120 часов
2. @player2 - 115 часов  
3. @player3 - 108 часов

🔥 Популярные игры:
1. Counter-Strike 2
2. Dota 2
3. Valorant
4. Apex Legends
5. Fortnite
        """
    await message.answer(stats_text)


@dp.message(F.text == "🎁 Спецпредложения")
async def show_specials(message: Message):
    specials_text = """
🎁 Специальные предложения

🎯 Для студентов:
• Скидка 15% в любое время
• Бесплатный час при первом посещении
• Специальные студенческие турниры

🎯 Для школьников:
• Скидка 20% с 14:00 до 17:00
• Бесплатные мастер-классы
• Школьные киберспортивные лиги

🔥 Акции недели:
• Понедельник: 2+1 час бесплатно
• Среда: Ladies Night - скидка 25% для девушек
• Пятница: Night Party - с 22:00 до 06:00 фиксированная цена

💫 Бонусные программы:
• Приведи 3 друзей - получи 5 часов бесплатно
• Играй 5 дней подряд - получи мерч клуба
        """
    await message.answer(specials_text)


@dp.message(F.text == "🤝 Найти напарника")
async def find_teammate(message: Message):
    teammate_text = """
🤝 Поиск напарников

Хочешь найти команду для игры? Мы поможем!

🎮 Доступные игры:
• CS2, Dota 2, Valorant
• Apex Legends, Fortnite  
• Overwatch 2, Rainbow Six

Как это работает:
1. Укажи свою игру и ранг
2. Найди подходящих игроков
3. Создай команду и играй!

Команды для поиска:
/find_teammate_cs2 - найти напарника в CS2
/find_teammate_dota - найти напарника в Dota 2
/find_teammate_valorant - найти напарника в Valorant

🎯 Также участвуй в наших микс-турнирах!
        """
    await message.answer(teammate_text)



@dp.message(Command("daily_challenge"))
async def daily_challenge(message: Message):
    challenge_text = """
🎯 Сегодняшний челлендж:

🔥 Headshot Master
Набери 50 хедшотов за один сеанс в любой шутер!

Награда:
• 50 бонусных баллов
• Шанс выиграть бесплатный час

Как участвовать:
1. Играй в любом шутере (CS2, Valorant и т.д.)
2. Сделай скриншот с 50+ хедшотами
3. Отправь скриншот в этот чат
4. Получи награду!

Удачи! 🎮
        """
    await message.answer(challenge_text)


@dp.message(Command("memes"))
async def send_meme(message: Message):
    memes = [
        "Когда твой тиммейт говорит 'я про' но проигрывает 0-10: 😂",
        "Твой ПК после 10 часов игры: 🥵",
        "Когда находишь баг в игре: 🕵️‍♂️",
        "Твой FPS после обновления драйверов: 📈",
        "Когда выигрываешь турнир: 🏆🎉"
    ]
    import random
    meme = random.choice(memes)
    await message.answer(f"🎮 Игровой мем:\n\n{meme}")


async def main():
    logger.info("Запуск Nicotin PC Club Bot...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())