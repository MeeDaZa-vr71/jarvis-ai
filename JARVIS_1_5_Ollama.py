"""JARVIS 1.4: bounded visual rule agent for Windows 11, no cloud AI.

Uses saved button images in ~/JARVIS_Buttons and Windows SendInput scan codes.
Runs only named, user-authored rules. Never purchases, sends messages or executes code.
"""
import ctypes
import io
import os
import json
import re
import time
from ctypes import wintypes
from pathlib import Path

import pyautogui as pg

pg.FAILSAFE = True
pg.PAUSE = 0.15
ROOT = Path.home() / 'JARVIS_Buttons'
ROOT.mkdir(exist_ok=True)
RULES_FILE = ROOT / 'rules_14.json'
SCANS = {'w': 0x11, 'a': 0x1e, 's': 0x1f, 'd': 0x20, 'space': 0x39,
         'enter': 0x1c, 'esc': 0x01, 'tab': 0x0f,
         'up': 0x48, 'down': 0x50, 'left': 0x4b, 'right': 0x4d}
EXT = {'up', 'down', 'left', 'right'}

class KBD(ctypes.Structure):
    _fields_ = [('wVk', wintypes.WORD), ('wScan', wintypes.WORD),
                ('dwFlags', wintypes.DWORD), ('time', wintypes.DWORD),
                ('dwExtraInfo', ctypes.c_size_t)]
class MOUSE(ctypes.Structure):
    _fields_ = [('dx', wintypes.LONG), ('dy', wintypes.LONG),
                ('mouseData', wintypes.DWORD), ('dwFlags', wintypes.DWORD),
                ('time', wintypes.DWORD), ('dwExtraInfo', ctypes.c_size_t)]
class HARDWARE(ctypes.Structure):
    _fields_ = [('uMsg', wintypes.DWORD), ('wParamL', wintypes.WORD),
                ('wParamH', wintypes.WORD)]
class U(ctypes.Union):
    _fields_ = [('ki', KBD), ('mi', MOUSE), ('hi', HARDWARE)]
class INPUT(ctypes.Structure):
    _anonymous_ = ('u',)
    _fields_ = [('type', wintypes.DWORD), ('u', U)]

user32 = ctypes.WinDLL('user32', use_last_error=True)
user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetWindowTextW.restype = ctypes.c_int

def active_window():
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(user32.GetForegroundWindow(), buf, 256)
    return buf.value

def key_event(key, release=False):
    flags = 0x0008 | (0x0001 if key in EXT else 0) | (0x0002 if release else 0)
    item = INPUT(type=1, ki=KBD(0, SCANS[key], flags, 0, 0))
    if user32.SendInput(1, ctypes.byref(item), ctypes.sizeof(INPUT)) != 1:
        raise ctypes.WinError(ctypes.get_last_error())

def hold(key, seconds):
    key_event(key)
    try:
        time.sleep(seconds)
    finally:
        key_event(key, True)

def valid_name(name):
    return isinstance(name, str) and bool(re.fullmatch(r'[A-Za-z0-9_-]{1,40}', name))

def image_path(name):
    return ROOT / (name + '.png')

def learn(name):
    if not valid_name(name):
        print('Имя: латинские буквы, цифры, _ или -')
        return
    print('Наведи курсор на центр кнопки и нажми Enter в консоли.')
    input('Enter: ')
    x, y = pg.position()
    sw, sh = pg.size()
    w, h = min(70, sw), min(70, sh)
    left = max(0, min(x - w // 2, sw - w))
    top = max(0, min(y - h // 2, sh - h))
    target = image_path(name)
    if target.exists() and input('Перезаписать? да/нет: ').lower().strip() != 'да':
        return
    pg.screenshot(region=(left, top, w, h)).save(target)
    print('Образец сохранён:', target)

def locate(name):
    path = image_path(name)
    if not valid_name(name) or not path.is_file():
        return None
    try:
        box = pg.locateOnScreen(str(path), grayscale=False)
        return pg.center(box) if box else None
    except pg.ImageNotFoundException:
        return None

def visible(name):
    return locate(name) is not None

def action(text):
    words = text.lower().split()
    if len(words) == 2 and words[0] in ('клик', 'двойной', 'найди') and valid_name(words[1]):
        return {'kind': words[0], 'name': words[1]}
    if len(words) == 3 and words[0] == 'держи' and words[1] in SCANS:
        try:
            seconds = float(words[2])
            if 0.1 <= seconds <= 5:
                return {'kind': 'hold', 'key': words[1], 'seconds': seconds}
        except ValueError:
            pass
    if len(words) == 2 and words[0] == 'пауза':
        try:
            seconds = float(words[1])
            if 0.1 <= seconds <= 20:
                return {'kind': 'pause', 'seconds': seconds}
        except ValueError:
            pass
    return None

def perform(step):
    kind = step['kind']
    if kind in ('клик', 'двойной', 'найди'):
        point = locate(step['name'])
        if point is None:
            print('Объект исчез:', step['name'])
            return False
        pg.moveTo(point.x, point.y, duration=0.3)
        if kind == 'клик':
            pg.click()
        elif kind == 'двойной':
            pg.doubleClick(interval=0.15)
    elif kind == 'hold':
        hold(step['key'], step['seconds'])
    elif kind == 'pause':
        time.sleep(step['seconds'])
    else:
        return False
    return True

def load_rules():
    try:
        obj = json.loads(RULES_FILE.read_text(encoding='utf-8'))
        if isinstance(obj, dict):
            return obj
    except (OSError, ValueError):
        pass
    return {}

def save_rules(data):
    RULES_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')

def add_rule(data, scenario):
    if not valid_name(scenario):
        print('Имя сценария: латиница, цифры, _ или -')
        return
    print('Правило: ЕСЛИ на экране есть образец, ТО выполнить действие.')
    print('Образец может быть play, next, win и т.п.; * = всегда.')
    trigger = input('Когда виден образец (или *): ').strip()
    if trigger != '*' and (not valid_name(trigger) or not image_path(trigger).exists()):
        print('Образец не сохранён. Используй «запомни имя».')
        return
    text = input('Действие (двойной play / клик next / держи w 2 / пауза 2): ').strip()
    step = action(text)
    if not step:
        print('Неверное действие.')
        return
    expected = input('После действия ждать появления образца? (имя или -): ').strip()
    if expected != '-' and (not valid_name(expected) or not image_path(expected).exists()):
        print('Образец проверки не найден.')
        return
    entry = {'when': trigger, 'do': step, 'expect': expected, 'cooldown': 2.0}
    data.setdefault(scenario, []).append(entry)
    save_rules(data)
    print('Правило сохранено:', entry)

def run_agent(data, scenario):
    rules = data.get(scenario)
    if not isinstance(rules, list) or not rules:
        print('Нет правил для сценария.')
        return
    print('Запускаю:', scenario, 'правил:', len(rules))
    print('Выполняется не более 20 действий. Ctrl+C в PowerShell остановит цикл.')
    print('Аварийная остановка мыши: верхний левый угол.')
    if input('Начать? да/нет: ').strip().lower() != 'да':
        return
    print('Переключись в Roblox: начало через 5 секунд.')
    time.sleep(5)
    last_used = [-1e9] * len(rules)
    count = 0
    idle = 0
    start = time.monotonic()
    while count < 20 and time.monotonic() - start < 180:
        # Do not type into PowerShell or other windows accidentally.
        title = active_window()
        if 'roblox' not in title.lower():
            print('Остановлено: активное окно не Roblox:', title)
            return
        now = time.monotonic()
        chosen = None
        for i, rule in enumerate(rules):
            if now - last_used[i] < float(rule.get('cooldown', 2)):
                continue
            trigger = rule.get('when')
            if trigger == '*' or (valid_name(trigger) and visible(trigger)):
                chosen = i
                break
        if chosen is None:
            idle += 1
            if idle >= 20:
                print('Не вижу подходящих объектов. Останавливаюсь.')
                return
            time.sleep(0.5)
            continue
        idle = 0
        rule = rules[chosen]
        last_used[chosen] = now
        count += 1
        print(f'Действие {count}: {rule["do"]}')
        if not perform(rule['do']):
            print('Действие не удалось, остановка.')
            return
        expected = rule.get('expect', '-')
        if expected != '-':
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline and not visible(expected):
                time.sleep(0.5)
            if not visible(expected):
                print('Проверка не прошла: не появился', expected)
                return
            print('Проверка пройдена:', expected)
        time.sleep(0.3)
    print('Агент завершил работу (лимит действий или времени).')


from ollama import chat

MODEL = os.getenv('OLLAMA_MODEL', 'gemma3:4b')
PROJECTS = Path.home() / 'AI_Assistant_Projects'
PROJECTS.mkdir(exist_ok=True)


def ask_model(task, screenshot=None):
    messages = [{'role':'user', 'content':task}]
    if screenshot is not None:
        messages[0]['images'] = [screenshot]
    return chat(model=MODEL, messages=messages, format='json' if screenshot else None).message.content


def screen_agent(goal):
    print('ИИ увидит снимки экрана. Закрой пароли и личные данные.')
    if input('Разрешить локальный анализ экрана? да/нет: ').strip().lower() != 'да':
        return
    print('Через 5 секунд переключись в Roblox.')
    time.sleep(5)
    for step_number in range(1, 9):
        if 'roblox' not in active_window().lower():
            print('Активное окно не Roblox. Останавливаюсь:', active_window())
            return
        screen = pg.screenshot().convert('RGB')
        original_w, original_h = screen.size
        scale = min(1.0, 1280 / max(original_w, original_h))
        if scale < 1:
            screen = screen.resize((round(original_w * scale), round(original_h * scale)))
        w,h = screen.size
        buf = io.BytesIO()
        screen.save(buf, format='JPEG', quality=80)
        prompt = (f'Ты анализируешь изображение Roblox размером {w}x{h}. Цель: {goal}. '
            'Выбери ровно ОДНО безопасное следующее действие по видимому экрану. '
            'Верни ТОЛЬКО JSON с полями action,x,y,key,seconds,reason. '
            'action одно из: click, double, move, hold, done. '
            'Координаты x,y в пикселях ПРИСЛАННОГО изображения. '
            'key одно из w,a,s,d,space,enter,esc,up,down,left,right. '
            'seconds число от 0.1 до 2.0. '
            'Если цель неясна, не видна или действие опасно, выбери done. '
            'Нельзя покупать, удалять, отправлять сообщения, вводить пароли, менять настройки или использовать чат. '
            'Никаких обходов защиты игры. Одно действие за раз.')
        try:
            raw = ask_model(prompt, buf.getvalue())
            decision = json.loads(raw)
            kind = decision.get('action')
            reason = str(decision.get('reason',''))[:250]
            print(f'Шаг {step_number}: {kind}. {reason}')
            if kind == 'done':
                return
            if kind not in ('click','double','move','hold'):
                print('Недопустимое действие.')
                return
            if kind == 'hold':
                key = decision.get('key')
                seconds = decision.get('seconds')
                if key not in SCANS or type(seconds) not in (float,int) or not 0.1 <= seconds <= 2:
                    print('Недопустимая клавиша или длительность.')
                    return
            else:
                x,y = decision.get('x'),decision.get('y')
                if type(x) is not int or type(y) is not int or not (0<=x<w and 0<=y<h):
                    print('Неверные координаты.')
                    return
                px = min(original_w-1, round(x/scale))
                py = min(original_h-1, round(y/scale))
                print('Точка:',px,py)
            if input('Выполнить действие? да/нет: ').strip().lower() != 'да':
                print('Отменено.')
                return
            # User must reactivate the game after typing confirmation.
            print('Переключись обратно в Roblox. Действие через 3 секунды.')
            time.sleep(3)
            if 'roblox' not in active_window().lower():
                print('Остановлено: Roblox не активен.')
                return
            if kind == 'hold':
                hold(key, seconds)
            else:
                pg.moveTo(px,py,duration=0.3)
                if kind == 'click': pg.click()
                if kind == 'double': pg.doubleClick(interval=0.15)
        except Exception as error:
            print('Ошибка ИИ или выполнения:', error)
            return
    print('Предел 8 действий достигнут.')


def write_code(task):
    if not task.strip():
        print('Опиши задачу.')
        return
    try:
        response = chat(model=MODEL, messages=[{'role':'user','content':
            'Напиши качественный исполняемый код Python 3 для задачи. Только код без Markdown. '
            'Не включай опасные скрытые действия. Задача: '+task}])
        text = response.message.content.strip()
        if text.startswith('```'):
            text = re.sub(r'^```(?:python)?\s*|\s*```$', '', text).strip()
        print('Начало кода:\n',text[:1200])
        if input('Сохранить код? да/нет: ').strip().lower() == 'да':
            target = next((PROJECTS / f'program_{i}.py' for i in range(1,10000)
                           if not (PROJECTS / f'program_{i}.py').exists()), None)
            if target:
                target.write_text(text,encoding='utf-8')
                print('Сохранено:',target)
        print('Код не запускается автоматически. Проверь перед запуском.')
    except Exception as error:
        print('Ошибка Ollama:',error)


print('JARVIS 1.5: Ollama + экран + мышь + клавиатура + написание кода')
print('Команды: ии нажми Play | код создай игру змейка | правило roblox | старт roblox | выход')
print('ИИ использует локальную модель:',MODEL)
print('Аварийная остановка мыши: верхний левый угол. Ctrl+C: выход.')
rules = load_rules()
while True:
    try:
        line = input('\nТы: ').strip()
        low = line.lower()
        if low in ('выход','стоп','exit'):
            break
        elif low.startswith('ии '):
            screen_agent(line[3:].strip())
        elif low.startswith('код '):
            write_code(line[4:].strip())
        elif low.startswith('запомни '):
            learn(line.split(' ',1)[1].strip())
        elif low.startswith('правило '):
            add_rule(rules,line.split(' ',1)[1].strip())
        elif low.startswith('старт '):
            run_agent(rules,line.split(' ',1)[1].strip())
        elif low == 'правила':
            for name,items in rules.items(): print(name,':',len(items),'правил')
        elif low == 'окно':
            print(active_window())
        elif low:
            print('Неизвестная команда.')
    except pg.FailSafeException:
        print('Аварийная остановка мыши.')
    except (KeyboardInterrupt,EOFError):
        break
    except Exception as error:
        print('Ошибка:',error)
print('JARVIS выключен.')
