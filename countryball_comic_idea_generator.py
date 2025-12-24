"""
🇵🇱 Countryball Comic Idea Bot с канонами из Wikipedia
Полный код бота для генерации идей комиксов в стиле Polandball
"""

import logging
import random
import sqlite3
from datetime import datetime
from typing import Dict, List, Tuple, Optional
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, 
    ContextTypes, MessageHandler, filters
)

# ========== НАСТРОЙКА ЛОГГИРОВАНИЯ ==========
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    handlers=[
        logging.FileHandler('countryball_bot.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ========== КОНФИГУРАЦИЯ ==========
class Config:
    """Конфигурация бота"""
    def __init__(self):
        self.TOKEN = "8514475694:AAHqNwFfadIXVYQnxIzJC-mjPqLmbkes9oY"  # Замените на свой токен от @BotFather
        self.ADMIN_IDS = []  # ID администраторов
        self.DATABASE_FILE = "countryball_bot.db"
        self.MAX_SAVED_IDEAS = 50
        self.IDEAS_PER_DAY = 100

config = Config()

# ========== БАЗА ДАННЫХ ==========
class Database:
    """Класс для работы с базой данных"""
    
    def __init__(self, db_file: str):
        self.db_file = db_file
        self.init_database()
    
    def init_database(self):
        """Инициализация базы данных"""
        conn = sqlite3.connect(self.db_file)
        c = conn.cursor()
        
        c.execute('''CREATE TABLE IF NOT EXISTS users
                     (user_id INTEGER PRIMARY KEY,
                      username TEXT,
                      first_name TEXT,
                      last_name TEXT,
                      join_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                      ideas_generated INTEGER DEFAULT 0,
                      last_idea_date DATE)''')
        
        c.execute('''CREATE TABLE IF NOT EXISTS saved_ideas
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      user_id INTEGER,
                      idea_text TEXT,
                      category TEXT,
                      tags TEXT,
                      save_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                      FOREIGN KEY (user_id) REFERENCES users (user_id))''')
        
        c.execute('''CREATE TABLE IF NOT EXISTS usage_logs
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      user_id INTEGER,
                      command TEXT,
                      timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
        
        conn.commit()
        conn.close()
    
    def get_connection(self):
        """Получить соединение с БД"""
        return sqlite3.connect(self.db_file)
    
    def log_usage(self, user_id: int, command: str):
        """Записать использование команды"""
        conn = self.get_connection()
        c = conn.cursor()
        c.execute("INSERT INTO usage_logs (user_id, command) VALUES (?, ?)", 
                  (user_id, command))
        conn.commit()
        conn.close()
    
    def save_user(self, user_id: int, username: str, first_name: str, last_name: str):
        """Сохранить/обновить информацию о пользователе"""
        conn = self.get_connection()
        c = conn.cursor()
        c.execute('''INSERT OR REPLACE INTO users 
                     (user_id, username, first_name, last_name) 
                     VALUES (?, ?, ?, ?)''',
                  (user_id, username, first_name, last_name))
        conn.commit()
        conn.close()
    
    def save_idea(self, user_id: int, idea_text: str, category: str, tags: str = ""):
        """Сохранить идею пользователя"""
        conn = self.get_connection()
        c = conn.cursor()
        
        c.execute("SELECT COUNT(*) FROM saved_ideas WHERE user_id = ?", (user_id,))
        count = c.fetchone()[0]
        
        if count >= config.MAX_SAVED_IDEAS:
            c.execute('''DELETE FROM saved_ideas 
                         WHERE id = (SELECT MIN(id) FROM saved_ideas WHERE user_id = ?)''',
                      (user_id,))
        
        c.execute('''INSERT INTO saved_ideas (user_id, idea_text, category, tags)
                     VALUES (?, ?, ?, ?)''',
                  (user_id, idea_text, category, tags))
        
        c.execute('''UPDATE users 
                     SET ideas_generated = ideas_generated + 1,
                         last_idea_date = DATE('now')
                     WHERE user_id = ?''', (user_id,))
        
        conn.commit()
        conn.close()
        return True
    
    def get_saved_ideas(self, user_id: int) -> List[Tuple]:
        """Получить сохраненные идеи пользователя"""
        conn = self.get_connection()
        c = conn.cursor()
        c.execute('''SELECT id, idea_text, category, save_date 
                     FROM saved_ideas 
                     WHERE user_id = ? 
                     ORDER BY save_date DESC''', (user_id,))
        ideas = c.fetchall()
        conn.close()
        return ideas
    
    def delete_idea(self, idea_id: int, user_id: int) -> bool:
        """Удалить сохраненную идею"""
        conn = self.get_connection()
        c = conn.cursor()
        c.execute("DELETE FROM saved_ideas WHERE id = ? AND user_id = ?", 
                  (idea_id, user_id))
        deleted = c.rowcount > 0
        conn.commit()
        conn.close()
        return deleted

db = Database(config.DATABASE_FILE)

# ========== КАНОНЫ COUNTRYBALLS (согласно Wikipedia) ==========

# Специальные формы согласно канонам
SPECIAL_FORMS = {
    "🇵🇱 Poland": {"form": "sphere", "special": "flag upside down (red on top)", "accessory": "plunger"},
    "🇮🇱 Israel": {"form": "cube", "special": "hypercube shape", "accessory": None},
    "🇰🇿 Kazakhstan": {"form": "brick", "special": "rectangular/carpet shape", "accessory": None},
    "🇸🇬 Singapore": {"form": "triangle", "special": "triangle shape", "accessory": None},
    "🇺🇸 USA": {"form": "sphere", "special": None, "accessory": "black sunglasses"},
    "🇬🇧 UK": {"form": "sphere", "special": None, "accessory": "top hat and monocle"},
    "🇦🇺 Australia": {"form": "sphere", "special": "drawn upside down", "accessory": "cork hat"},
    "🇷🇺 Russia": {"form": "sphere", "special": None, "accessory": "ushanka hat with red star"},
    "🇫🇷 France": {"form": "sphere", "special": None, "accessory": "beret"},
    "🇧🇷 Brazil": {"form": "sphere", "special": "often with soccer ball pattern", "accessory": None},
    "🇳🇱 Netherlands": {"form": "sphere", "special": "pink/purple eyes (on drugs)", "accessory": "tulip"},
    "🇫🇮 Finland": {"form": "sphere", "special": "always serious/angry", "accessory": "knife and vodka"},
    "🇨🇳 China": {"form": "sphere", "special": "narrow eyes", "accessory": None},
    "🇻🇳 Vietnam": {"form": "sphere", "special": "narrow eyes", "accessory": "conical hat"},
    "🇸🇪 Sweden": {"form": "sphere", "special": None, "accessory": "viking helmet"},
    "🇳🇴 Norway": {"form": "sphere", "special": None, "accessory": "viking helmet"},
    "🇩🇰 Denmark": {"form": "sphere", "special": None, "accessory": "viking helmet"},
    "🇲🇽 Mexico": {"form": "sphere", "special": None, "accessory": "sombrero"},
    "🇱🇻 Latvia": {"form": "sphere", "special": None, "accessory": "potatoes"},
    "🇧🇾 Belarus": {"form": "sphere", "special": "sometimes with third eye (Chernobyl)", "accessory": "Lukashenko mustache"},
    "🇨🇭 Switzerland": {"form": "sphere", "special": None, "accessory": "watch"},
    "🇮🇹 Italy": {"form": "sphere", "special": None, "accessory": "pasta or pizza"},
    "🇯🇵 Japan": {"form": "sphere", "special": None, "accessory": "samurai helmet or anime hair"},
    "🇰🇷 Korea": {"form": "sphere", "special": None, "accessory": "kimchi"},
    "🇨🇦 Canada": {"form": "sphere", "special": None, "accessory": "maple leaf or hockey stick"},
    "🇮🇳 India": {"form": "sphere", "special": None, "accessory": "turban"},
    "🇪🇸 Spain": {"form": "sphere", "special": None, "accessory": "bull horns"},
    "🇵🇹 Portugal": {"form": "sphere", "special": None, "accessory": "cod fish"},
    "🇬🇷 Greece": {"form": "sphere", "special": None, "accessory": "laurel wreath"},
    "🇹🇷 Turkey": {"form": "sphere", "special": None, "accessory": "fez"},
    "🇵🇰 Pakistan": {"form": "sphere", "special": None, "accessory": "cricket bat"},
}

# Страны с гербами-повязками (coats of arms as bandages)
BANDAGE_COUNTRIES = [
    "🇷🇸 Serbia",
    "🇦🇹 Austria",
    "🇭🇺 Hungary",
    "🇭🇷 Croatia",
    "🇸🇮 Slovenia",
    "🇲🇪 Montenegro",
    "🇧🇦 Bosnia",
    "🇦🇱 Albania",
    "🇧🇬 Bulgaria",
    "🇷🇴 Romania",
    "🇲🇩 Moldova",
]

# Эмоции через форму глаз (без зрачков!)
EYE_EMOTIONS = {
    "happy": "wide curved eyes (like UwU)",
    "angry": "sharp angled eyes >:(",
    "sad": "downward curved eyes :(",
    "surprised": "large round eyes O_O",
    "neutral": "simple dots or lines · ·",
    "sleepy": "horizontal lines or closed eyes — —",
    "suspicious": "narrow slanted eyes -_-",
    "crazy": "swirly or star-shaped eyes @_@",
    "determined": "sharp focused eyes >_<",
    "high/drugged": "pink/purple spirals or hearts (Netherlands)",
}

# Ломаный английский по странам
BROKEN_ENGLISH = {
    "🇵🇱 Poland": "Poland cannot into space!",
    "🇷🇺 Russia": "Russia stronk! Of invade for protect!",
    "🇩🇪 Germany": "Germany cannot fun. Must work. Ordnung!",
    "🇫🇷 France": "France surrender! White flag of baguette!",
    "🇮🇹 Italy": "Italy of pizza! Mama mia!",
    "🇪🇸 Spain": "Spain of siesta! Mañana, mañana!",
    "🇬🇧 UK": "Jolly good! Pip pip, cheerio! Tea time!",
    "🇺🇸 USA": "'Murica! Freedom! Democracy!",
    "🇨🇳 China": "China numba one! Taiwan is China!",
    "🇯🇵 Japan": "Japan kawaii! Anime! Desu!",
    "🇰🇷 Korea": "Korea fighting! Oppa!",
    "🇮🇳 India": "India very spicy! Bollywood dance!",
    "🇧🇷 Brazil": "Brazil of carnival! HUEHUEHUE!",
    "🇲🇽 Mexico": "Mexico of tacos! ¡Ay caramba!",
    "🇹🇷 Turkey": "Turkey kebab! Ottoman stronk!",
    "🇸🇪 Sweden": "Sweden of meatballs! Ikea!",
    "🇫🇮 Finland": "Finland cold. Drink vodka. Perkele!",
    "🇳🇱 Netherlands": "Netherlands high. Tulips. Cheese.",
    "🇨🇦 Canada": "Canada sorry! Maple syrup, eh?",
    "🇦🇺 Australia": "Australia upside down! Crikey!",
}

# Специальные персонажи
SPECIAL_CHARACTERS = {
    "Reichtangle": {"description": "Antagonist, represents imperial Germany", "form": "rectangle with German flag"},
    "European Union": {"description": "Bureaucratic super-country", "form": "sphere with EU flag"},
    "NATO": {"description": "Military alliance", "form": "sphere with NATO symbol"},
    "United Nations": {"description": "World organization", "form": "sphere with UN flag"},
    " Antarctica": {"description": "No permanent population", "form": "sphere with white/blue"},
    "Sealand": {"description": "Micro-nation", "form": "sphere with Sealand flag"},
    "Kosovo": {"description": "Partially recognized", "form": "sphere with Kosovo flag"},
    "Taiwan": {"description": "Disputed status", "form": "sphere with Taiwan flag"},
    "Palestine": {"description": "Partially recognized", "form": "sphere with Palestine flag"},
}

# ========== ГЕНЕРАТОРЫ ИДЕЙ С КАНОНАМИ ==========

class CanonicalIdeaGenerator:
    """Генератор идей, строго следующий канонам Countryballs"""
    
    @staticmethod
    def get_random_country():
        """Получить случайную страну с её каноничными атрибутами"""
        country = random.choice(list(SPECIAL_FORMS.keys()))
        data = SPECIAL_FORMS[country]
        return {
            "name": country,
            "form": data["form"],
            "special": data["special"],
            "accessory": data["accessory"],
            "has_bandage": country in BANDAGE_COUNTRIES,
            "broken_english": BROKEN_ENGLISH.get(country, "I of country!")
        }
    
    @staticmethod
    def generate_canonical_idea() -> Tuple[str, str, str]:
        """Сгенерировать идею, строго следующую канонам"""
        # Выбираем страны
        countries = [CanonicalIdeaGenerator.get_random_country() for _ in range(random.randint(2, 3))]
        
        # Выбираем эмоции
        emotions = [random.choice(list(EYE_EMOTIONS.keys())) for _ in range(len(countries))]
        
        # Создаем описание
        country_desc = []
        for i, country in enumerate(countries):
            desc = f"• {country['name']}: "
            desc += f"Форма: {country['form']}"
            if country['special']:
                desc += f", Особое: {country['special']}"
            if country['accessory']:
                desc += f", Атрибут: {country['accessory']}"
            if country['has_bandage']:
                desc += f", Герб как повязка на глазу"
            desc += f", Эмоция: {emotions[i]} ({EYE_EMOTIONS[emotions[i]]})"
            country_desc.append(desc)
        
        # Создаем диалог с ломаным английским
        dialogue = []
        for country in countries[:2]:  # Только для первых двух стран
            if random.random() > 0.3:  # 70% chance of broken English
                line = f"{country['name'].split()[1]}: \"{country['broken_english']}\""
            else:
                # Иногда нормальный английский для контраста
                lines = [
                    f"{country['name'].split()[1]}: \"We must discuss this matter seriously.\"",
                    f"{country['name'].split()[1]}: \"The geopolitical situation requires analysis.\"",
                    f"{country['name'].split()[1]}: \"Let us negotiate peacefully.\"",
                ]
                line = random.choice(lines)
            dialogue.append(line)
        
        # Генерируем ситуацию
        situations = [
            "встречаются на международном саммите",
            "спорят о границах в интернетах",
            "делят природные ресурсы",
            "обсуждают исторические события",
            "соревнуются в спортивных соревнованиях",
            "торгуют на мировом рынке",
            "пытаются заключить союз",
            "выясняют, чья культура лучше",
            "спасаются от глобальной катастрофы",
            "путешествуют по миру вместе",
        ]
        
        situation = random.choice(situations)
        
        # Создаем полную идею
        idea_text = f"""🎨 Каноничная идея для Countryball комикса

📝 Сцена: {situation}

👥 Персонажи (со всеми канонами):
{chr(10).join(country_desc)}

💬 Пример диалога (с ломаным английским):
{dialogue[0] if len(dialogue) > 0 else ''}
{dialogue[1] if len(dialogue) > 1 else ''}

🎯 Ключевые каноны для этой идеи:
• Все контуры рисуются ВРУЧНУЮ (без инструментов «круг»/«линия»)
• Нет рук, ног, ртов, зрачков - только глаза
• Эмоции только через форму глаз
• Флаги рисуются от руки, цвета аутентичные
• {random.choice(['MS Paint стиль', 'Нарочито простой рисунок', '«Кривые» линии'])}

🖌️ Совет по рисованию: Используйте только кисть в Paint, не добавляйте тени/градиенты.
"""
        
        tags = "канон, " + ", ".join([c['name'].split()[1] if ' ' in c['name'] else c['name'] for c in countries])
        return idea_text, "canonical", tags
    
    @staticmethod
    def generate_polandball_focused() -> Tuple[str, str, str]:
        """Сгенерировать идею с фокусом на Польшу (главный персонаж)"""
        poland = {
            "name": "🇵🇱 Poland",
            "form": "sphere",
            "special": "flag upside down (red on top) - ОБЯЗАТЕЛЬНО!",
            "accessory": "plunger",
            "has_bandage": False,
            "broken_english": "Poland cannot into space! Why always pick on Poland?"
        }
        
        # Выбираем противника для Польши
        opponents = ["🇩🇪 Germany", "🇷🇺 Russia", "🇺🇸 USA", "🇬🇧 UK", "Reichtangle"]
        opponent_name = random.choice(opponents)
        
        if opponent_name == "Reichtangle":
            opponent = SPECIAL_CHARACTERS["Reichtangle"]
            opponent_desc = f"• {opponent_name}: {opponent['description']}, Форма: {opponent['form']}"
        else:
            opponent_data = SPECIAL_FORMS.get(opponent_name, {"form": "sphere", "special": None, "accessory": None})
            opponent_desc = f"• {opponent_name}: Форма: {opponent_data['form']}"
            if opponent_data['accessory']:
                opponent_desc += f", Атрибут: {opponent_data['accessory']}"
        
        # Исторические/современные конфликты
        conflicts = [
            ("раздел Польши", "historical"),
            "вступление в НАТО",
            "миграционный кризис",
            "спор о Второй мировой войне",
            "евроинтеграция",
            "спор о границах",
            "экономическая конкуренция",
            "культурные различия",
        ]
        
        conflict = random.choice(conflicts)
        if isinstance(conflict, tuple):
            conflict, conflict_type = conflict
        else:
            conflict_type = "modern"
        
        idea_text = f"""🇵🇱 Идея с Polandball (главным персонажем)

⚔️ Конфликт: {conflict} ({conflict_type})

👥 Персонажи:
• 🇵🇱 Poland: Форма: sphere, Особое: ФЛАГ ВВЕРХ НОГАМИ (красный сверху!), Атрибут: plunger, Эмоция: sad/angry
{opponent_desc}, Эмоция: arrogant/angry

🎭 Сюжетная арка:
1. Poland пытается что-то сделать/объяснить
2. {opponent_name.split()[0] if opponent_name != 'Reichtangle' else 'Reichtangle'} высмеивает/мешает Poland
3. Poland отвечает своим фирменным ломаным английским
4. {random.choice(['Неожиданный поворот', 'Появление третьей стороны', 'Абсурдный финал'])}

💬 Обязательные реплики:
Poland: "Poland cannot into {random.choice(['space', 'EU', 'technology', 'rich club'])}!"
{opponent_name.split()[0] if opponent_name != 'Reichtangle' else 'Reichtangle'}: "{random.choice(['Silly Poland!', 'You will never into!', 'We are better!'])}"

⚠️ ВАЖНО для этого комикса:
• Poland ВСЕГДА с перевернутым флагом (красный сверху)
• НИКАКИХ инструментов «круг» - рисуем от руки
• Ломаный английский для Польши ОБЯЗАТЕЛЕН
• Эмоции только через глаза (никаких ртов!)
"""
        
        tags = "polandball, главный персонаж, " + opponent_name.split()[1] if ' ' in opponent_name else opponent_name
        return idea_text, "polandball", tags
    
    @staticmethod
    def generate_special_forms_idea() -> Tuple[str, str, str]:
        """Идея с нетрадиционными формами (куб, кирпич и т.д.)"""
        special_countries = ["🇮🇱 Israel", "🇰🇿 Kazakhstan", "🇸🇬 Singapore"]
        special = random.choice(special_countries)
        special_data = SPECIAL_FORMS[special]
        
        # Обычная страна для контраста
        regular_countries = [c for c in SPECIAL_FORMS.keys() if c not in special_countries and SPECIAL_FORMS[c]["form"] == "sphere"]
        regular = random.choice(regular_countries[:10])  # Берем первые 10 обычных стран
        
        idea_text = f"""🔷 Идея с нетрадиционными формами Countryballs

🎯 Фокус на: {special} ({special_data['form']}) vs {regular} (sphere)

📐 Особые формы (согласно канонам):
• {special}: {special_data['form'].upper()} форма! {special_data['special'] if special_data['special'] else ''}
• {regular}: Обычная sphere форма

🤔 Конфликт форм:
{special} пытается объяснить {regular}, почему он {special_data['form']}, а не sphere.
{regular} не понимает и смеется над {special.split()[1]}.

💡 Идея для юмора:
{special} может пытаться "катиться" как sphere, но у него не получается.
Или {special} хвастается своей уникальной формой.

🎨 Важно для рисования:
• {special}: Рисовать как {special_data['form']} (НЕ как sphere!)
• Все равно рисовать ВРУЧНУЮ, даже {special_data['form']}
• Цвета флагов аутентичные
• Нет дополнительных деталей на форме

🔄 Другие особые формы для вдохновения:
• 🇮🇱 Israel: cube (гиперкуб)
• 🇰🇿 Kazakhstan: brick/rectangle (кирпич)
• 🇸🇬 Singapore: triangle (треугольник)
• Michigan: cube (в американском контексте)
"""
        
        tags = f"особая форма, {special_data['form']}, {special.split()[1]}, {regular.split()[1]}"
        return idea_text, "special_forms", tags
    
    @staticmethod
    def generate_cultural_stereotypes_idea() -> Tuple[str, str, str]:
        """Идея, использующая культурные стереотипы и атрибуты"""
        # Страны с яркими стереотипами
        stereotypical = [
            ("🇫🇮 Finland", "always drunk/serious, with knife and vodka"),
            ("🇳🇱 Netherlands", "on drugs, pink/purple eyes, tulips"),
            ("🇧🇷 Brazil", "always laughing HUEHUEHUE, soccer"),
            ("🇫🇷 France", "surrenders quickly, beret, baguette"),
            ("🇬🇧 UK", "tea, monocle, top hat, nostalgia for empire"),
            ("🇮🇹 Italy", "pasta, pizza, gestures, mama mia"),
            ("🇷🇺 Russia", "ushanka, vodka, bears, stronk"),
            ("🇺🇸 USA", "sunglasses, freedom, democracy, burgers"),
            ("🇯🇵 Japan", "anime, technology, bowing, sushi"),
            ("🇦🇺 Australia", "upside down, dangerous animals, cork hat"),
        ]
        
        country1, stereotype1 = random.choice(stereotypical)
        country2, stereotype2 = random.choice([c for c in stereotypical if c[0] != country1])
        
        clash_ideas = [
            f"{country1.split()[1]} и {country2.split()[1]} спорят, чья национальная черта лучше",
            f"{country1.split()[1]} пытается научить {country2.split()[1]} своему стереотипному поведению",
            f"{country1.split()[1]} и {country2.split()[1]} обнаруживают, что их стереотипы мешают общению",
            f"Культурное недопонимание между {country1.split()[1]} и {country2.split()[1]}",
        ]
        
        idea_text = f"""🎭 Идея с культурными стереотипами Countryballs

🌍 Культурный конфликт: {random.choice(clash_ideas)}

👥 Персонажи и их стереотипы (по канонам):
• {country1}: {stereotype1}
• {country2}: {stereotype2}

🎪 Возможные сцены:
1. Встреча в международном баре/аэропорту/интернете
2. Каждый демонстрирует свои стереотипные черты
3. Непонимание/смех/конфликт из-за культурных различий
4. {random.choice(['Неожиданная дружба', 'Компромисс', 'Абсурдный итог'])}

🍻 Пример развития:
{country1.split()[1]} делает что-то типичное для своего стереотипа.
{country2.split()[1]} реагирует согласно своему стереотипу.
Оба говорят на ломаном английском со своим акцентом.

⚠️ По канонам:
• Стереотипы - основа юмора Countryballs
• Но без оскорблений - только добродушная сатира
• Атрибуты рисуются просто (условно)
• Все персонажи male по умолчанию

💬 Фразы в характере:
{country1.split()[1]}: "{BROKEN_ENGLISH.get(country1, 'I am of country!')}"
{country2.split()[1]}: "{BROKEN_ENGLISH.get(country2, 'No, I am of better country!')}"
"""
        
        tags = f"стереотипы, культура, {country1.split()[1]}, {country2.split()[1]}"
        return idea_text, "stereotypes", tags

# ========== ОБРАБОТЧИКИ КОМАНД ==========

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start"""
    user = update.effective_user
    db.save_user(user.id, user.username, user.first_name, user.last_name)
    db.log_usage(user.id, "start")
    
    # Упрощенное сообщение без сложного форматирования
    welcome_text = f"""
🎨 Привет, {user.first_name}! Добро пожаловать в Canonical Countryball Idea Bot! 🇵🇱

Я генерирую идеи для комиксов, СТРОГО следующих канонам Countryballs/Polandball из Wikipedia!

📋 Ключевые каноны, которые я соблюдаю:
• Всё рисуется ВРУЧНУЮ (нет инструментов «круг»/«линия»)
• Нет рук, ног, ртов, зрачков
• Польша ВСЕГДА с перевернутым флагом
• Ломаный английский для неанглоязычных стран
• Специальные формы: Израиль (куб), Казахстан (кирпич) и т.д.

📝 Доступные команды:
/canonical - 🎲 Идея, строго по канонам
/polandball - 🇵🇱 Идея с Polandball (главным героем)
/special - 🔷 Идея с нетрадиционными формами
/stereotypes - 🎭 Идея с культурными стереотипами
/rules_canon - 📋 Правила рисования (каноны)
/myideas - 💾 Мои сохраненные идеи
/help - ❓ Помощь

💡 Совет: Начните с /canonical для идеи со всеми правилами!
"""
    
    keyboard = [
        [InlineKeyboardButton("🎲 По канонам", callback_data="canonical_idea")],
        [InlineKeyboardButton("🇵🇱 Polandball", callback_data="polandball_idea")],
        [InlineKeyboardButton("📋 Правила", callback_data="rules_canon")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    # Без форматирования для избежания ошибок
    await update.message.reply_text(
        welcome_text, 
        parse_mode=None,
        reply_markup=reply_markup
    )

async def canonical_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Генерация каноничной идеи"""
    user = update.effective_user
    db.log_usage(user.id, "canonical_idea")
    await generate_and_send_canonical_idea(update, context, "canonical", user.id)

async def polandball_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Генерация идеи с Polandball"""
    user = update.effective_user
    db.log_usage(user.id, "polandball_idea")
    await generate_and_send_canonical_idea(update, context, "polandball", user.id)

async def special_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Генерация идеи с особыми формами"""
    user = update.effective_user
    db.log_usage(user.id, "special_forms_idea")
    await generate_and_send_canonical_idea(update, context, "special_forms", user.id)

async def stereotypes_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Генерация идеи со стереотипами"""
    user = update.effective_user
    db.log_usage(user.id, "stereotypes_idea")
    await generate_and_send_canonical_idea(update, context, "stereotypes", user.id)

async def generate_and_send_canonical_idea(update: Update, context: ContextTypes.DEFAULT_TYPE, 
                                         idea_type: str, user_id: int):
    """Сгенерировать и отправить каноничную идею"""
    generator = CanonicalIdeaGenerator()
    
    if idea_type == "canonical":
        idea_text, category, tags = generator.generate_canonical_idea()
        title = "🎲 Каноничная идея для Countryball комикса:"
    elif idea_type == "polandball":
        idea_text, category, tags = generator.generate_polandball_focused()
        title = "🇵🇱 Идея с Polandball (главным персонажем):"
    elif idea_type == "special_forms":
        idea_text, category, tags = generator.generate_special_forms_idea()
        title = "🔷 Идея с нетрадиционными формами:"
    elif idea_type == "stereotypes":
        idea_text, category, tags = generator.generate_cultural_stereotypes_idea()
        title = "🎭 Идея с культурными стереотипами:"
    else:
        idea_text, category, tags = generator.generate_canonical_idea()
        title = "🎲 Идея для комикса:"
    
    # Сохраняем в контекст для кнопки "Сохранить"
    context.user_data['last_idea'] = {
        'text': idea_text,
        'category': category,
        'tags': tags,
        'type': idea_type
    }
    
    keyboard = [
        [
            InlineKeyboardButton("💾 Сохранить", callback_data="save_idea"),
            InlineKeyboardButton("🔄 Ещё", callback_data=f"{idea_type}_idea")
        ],
        [
            InlineKeyboardButton("🎲 По канонам", callback_data="canonical_idea"),
            InlineKeyboardButton("🇵🇱 Polandball", callback_data="polandball_idea"),
            InlineKeyboardButton("🔷 Особые формы", callback_data="special_forms_idea")
        ],
        [
            InlineKeyboardButton("🎭 Стереотипы", callback_data="stereotypes_idea"),
            InlineKeyboardButton("📋 Правила", callback_data="rules_canon")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    message = f"{title}\n\n{idea_text}"
    
    if update.callback_query:
        await update.callback_query.edit_message_text(
            message, 
            parse_mode=None,  # Без форматирования
            reply_markup=reply_markup
        )
    else:
        await update.message.reply_text(
            message, 
            parse_mode=None,  # Без форматирования
            reply_markup=reply_markup
        )

async def rules_canon_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать правила рисования по канонам"""
    db.log_usage(update.effective_user.id, "rules_canon")
    
    rules_text = """
📋 ОФИЦИАЛЬНЫЕ КАНОНЫ COUNTRYBALLS (согласно Wikipedia)

🎨 СТИЛИСТИЧЕСКИЕ ПРАВИЛА (обязательно):
1.  Всё рисуется ВРУЧНУЮ — НЕТ инструментам «круг», «линия», «заливка»
2.  Без частей тела — НЕТ рук, ног, ртов, бровей, волос, зрачков
3.  Только глаза — эмоции ТОЛЬКО через форму глаз
4.  Флаги от руки — рисуются, не вставляются, цвета аутентичные
5.  Простой стиль — как в MS Paint, ценится «кривость»

🇵🇱 СПЕЦИАЛЬНЫЕ ПРАВИЛА ДЛЯ СТРАН (обязательно):
• Польша: Флаг ВСЕГДА перевернут (красный сверху)
• Израиль: КУБ (гиперкуб), не шар
• Казахстан: КИРПИЧ/прямоугольник
• Сингапур: ТРЕУГОЛЬНИК
• Страны с гербом сбоку (Сербия и др.): герб как ПОВЯЗКА НА ГЛАЗУ

🎭 КУЛЬТУРНЫЕ КАНОНЫ:
• Ломаный английский — неанглоязычные страны говорят с ошибками
• Стереотипные атрибуты — ушанка (Россия), тюльпан (Нидерланды) и т.д.
• Все персонажи male — по умолчанию «он»
• Специальные персонажи — Reichtangle (прямоугольник), антагонист

⚠️ ЧТО НЕЛЬЗЯ ДЕЛАТЬ:
1.  Использовать инструменты рисования
2.  Добавлять зрачки, рты, руки
3.  Рисовать Польшу с правильным флагом
4.  Делать Израиль круглым
5.  Использовать нормальный английский для комического эффекта

✅ ЧТО НУЖНО ДЕЛАТЬ:
1.  Рисовать как в Paint (просто, «криво»)
2.  Соблюдать специальные формы
3.  Использовать стереотипы для юмора
4.  Выражать эмоции только глазами
5.  Следовать устоявшимся атрибутам

Примеры каноничных комиксов: r/polandball
"""
    
    keyboard = [[InlineKeyboardButton("🔙 Назад к генератору", callback_data="back_to_generator")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if update.callback_query:
        await update.callback_query.edit_message_text(
            rules_text, 
            parse_mode=None,  # Без форматирования
            reply_markup=reply_markup
        )
    else:
        await update.message.reply_text(rules_text, parse_mode=None)  # Без форматирования

async def my_ideas_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать сохраненные идеи пользователя"""
    user = update.effective_user
    db.log_usage(user.id, "my_ideas")
    
    ideas = db.get_saved_ideas(user.id)
    
    if not ideas:
        await update.message.reply_text(
            "💾 У вас пока нет сохраненных идей.\n\nСгенерируйте идею с помощью /canonical и нажмите кнопку '💾 Сохранить'!",
            parse_mode=None
        )
        return
    
    ideas_text = "💾 Ваши сохраненные идеи:\n\n"
    
    for i, (idea_id, idea_text, category, save_date) in enumerate(ideas[:5], 1):
        preview = idea_text[:100] + "..." if len(idea_text) > 100 else idea_text
        ideas_text += f"{i}. ID:{idea_id} ({category}, {save_date[:10]})\n{preview}\n\n"
    
    if len(ideas) > 5:
        ideas_text += f"... и еще {len(ideas) - 5} идей\n"
    
    ideas_text += "\nЧтобы удалить идею, отправьте команду /delete [ID]"
    
    await update.message.reply_text(ideas_text, parse_mode=None)

async def delete_idea_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Удалить сохраненную идею"""
    user = update.effective_user
    
    if not context.args:
        await update.message.reply_text(
            "❌ Использование: /delete [ID_идеи]\n\nНапример: /delete 5\n\nID идеи можно посмотреть в /myideas",
            parse_mode=None
        )
        return
    
    try:
        idea_id = int(context.args[0])
        if db.delete_idea(idea_id, user.id):
            await update.message.reply_text(
                f"✅ Идея с ID {idea_id} успешно удалена!",
                parse_mode=None
            )
        else:
            await update.message.reply_text(
                f"❌ Идея с ID {idea_id} не найдена или у вас нет к ней доступа.",
                parse_mode=None
            )
    except ValueError:
        await update.message.reply_text("❌ ID должен быть числом!", parse_mode=None)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать справку"""
    help_text = """
🆘 Справка по Canonical Countryball Idea Bot:

🎲 Генерация идей (все по канонам):
/canonical - Идея, строго по всем правилам
/polandball - Идея с Polandball (главным героем)
/special - Идея с нетрадиционными формами (куб, кирпич)
/stereotypes - Идея с культурными стереотипами

💾 Управление идеями:
/myideas - Показать сохраненные идеи
/delete [ID] - Удалить сохраненную идею

📚 Информация о канонах:
/rules_canon - Полные правила рисования Countryballs
/help - Эта справка
/start - Перезапустить бота

⚠️ ВАЖНО: Все идеи генерируются строго согласно канонам из Wikipedia:
• Всё рисуется вручную (нет инструментов)
• Нет рук, ног, ртов, зрачков
• Специальные формы для некоторых стран
• Ломаный английский
• Культурные стереотипы

💡 Совет: Начните с /canonical для полноценной каноничной идеи!
"""
    await update.message.reply_text(help_text, parse_mode=None)

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик inline-кнопок"""
    query = update.callback_query
    await query.answer()
    
    user = update.effective_user
    data = query.data
    
    if data.startswith(("canonical_idea", "polandball_idea", "special_forms_idea", "stereotypes_idea")):
        idea_type = data.replace("_idea", "")
        db.log_usage(user.id, f"{idea_type}_idea")
        await generate_and_send_canonical_idea(update, context, idea_type, user.id)
    
    elif data == "save_idea":
        if 'last_idea' in context.user_data:
            idea_data = context.user_data['last_idea']
            db.save_idea(
                user.id, 
                idea_data['text'], 
                idea_data['category'],
                idea_data['tags']
            )
            await query.answer("✅ Идея сохранена! Посмотреть: /myideas", show_alert=True)
        else:
            await query.answer("❌ Нет идеи для сохранения", show_alert=True)
    
    elif data == "rules_canon":
        db.log_usage(user.id, "rules_canon")
        await rules_canon_command(update, context)
    
    elif data == "back_to_generator":
        await generate_and_send_canonical_idea(update, context, "canonical", user.id)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка текстовых сообщений"""
    message = update.message.text.lower()
    
    if any(word in message for word in ['привет', 'hello', 'start', 'начать']):
        await start_command(update, context)
    elif any(word in message for word in ['правила', 'rules', 'каноны']):
        await rules_canon_command(update, context)
    elif any(word in message for word in ['идея', 'idea', 'новую', 'еще']):
        await canonical_command(update, context)
    elif any(word in message for word in ['помощь', 'help', 'команды']):
        await help_command(update, context)
    else:
        await update.message.reply_text(
            "🤔 Не понял запрос. Используйте /help для списка команд или /start для начала.",
            parse_mode=None
        )

# ========== ЗАПУСК БОТА ==========

def main():
    """Основная функция запуска бота"""
    
    if config.TOKEN == "ВАШ_ТОКЕН_БОТА_ЗДЕСЬ":
        print("❌ ОШИБКА: Замените TOKEN в Config на свой токен от @BotFather!")
        print("1. Напишите @BotFather в Telegram")
        print("2. Отправьте /newbot")
        print("3. Получите токен и вставьте его в код")
        return
    
    application = Application.builder().token(config.TOKEN).build()
    
    # Регистрируем обработчики команд
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("canonical", canonical_command))
    application.add_handler(CommandHandler("polandball", polandball_command))
    application.add_handler(CommandHandler("special", special_command))
    application.add_handler(CommandHandler("stereotypes", stereotypes_command))
    application.add_handler(CommandHandler("rules_canon", rules_canon_command))
    application.add_handler(CommandHandler("myideas", my_ideas_command))
    application.add_handler(CommandHandler("delete", delete_idea_command))
    application.add_handler(CommandHandler("help", help_command))
    
    # Регистрируем обработчик inline-кнопок
    application.add_handler(CallbackQueryHandler(button_handler))
    
    # Регистрируем обработчик текстовых сообщений
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # Запускаем бота
    print("=" * 50)
    print("🚀 Canonical Countryball Idea Bot запущен!")
    print("=" * 50)
    print("🤖 Бот генерирует идеи СТРОГО по канонам Wikipedia")
    print("💾 База данных инициализирована")
    print("📝 Логи записываются в countryball_bot.log")
    print("🛑 Для остановки нажмите Ctrl+C")
    print("=" * 50)
    
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n🛑 Бот остановлен пользователем")
    except Exception as e:
        print(f"❌ Критическая ошибка: {e}")
        logger.error(f"Critical error: {e}", exc_info=True)