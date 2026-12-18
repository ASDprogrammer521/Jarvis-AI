from PyQt6.QtCore import QEvent, Qt, QTimer
from PyQt6.QtGui import QColor, QKeySequence, QPainter, QShortcut
from PyQt6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                             QPushButton, QVBoxLayout, QWidget)

from ui.theme import C, patch_cfg, read_cfg

LANGS = ("en", "uz", "ru")

_T = """Welcome|Xush kelibsiz|Добро пожаловать
Enter your Gemini API key to bring the assistant online.|Yordamchini ishga tushirish uchun Gemini API kalitini kiriting.|Введите ключ Gemini API, чтобы запустить помощника.
Home|Bosh sahifa|Главная
Chat|Suhbat|Чат
Dashboard|Boshqaruv paneli|Панель
Phone|Telefon|Телефон
Smart Home|Aqlli uy|Умный дом
Hand Space|Qo‘l maydoni|Пространство рук
Logs|Loglar|Логи
Voice & AI|Ovoz va AI|Голос и ИИ
Settings|Sozlamalar|Настройки
Your AI Assistant|Sizning AI yordamchingiz|Ваш ИИ-помощник
General|Umumiy|Общие
Appearance|Ko‘rinish|Внешний вид
Gestures|Imo-ishoralar|Жесты
Modules|Modullar|Модули
Plugins|Plaginlar|Плагины
Nudges|Eslatmalar|Напоминания
Memory|Xotira|Память
About|Dastur haqida|О программе
Close|Yopish|Закрыть
Cancel|Bekor qilish|Отмена
Confirm|Tasdiqlash|Подтвердить
Connect|Ulanish|Подключить
Remove|O‘chirish|Удалить
Toggle|Almashtirish|Переключить
Search messages|Xabarlarni qidirish|Поиск сообщений
Assistant name|Yordamchi ismi|Имя помощника
Your name|Ismingiz|Ваше имя
Launch at login|Kompyuter yonganda ishga tushsin|Запускать при входе
Morning brief|Tonggi xulosa|Утренняя сводка
Automatic day / night|Avtomatik kun / tun|Авто день / ночь
Boot intro|Ishga tushish animatsiyasi|Заставка при запуске
Rendering quality|Grafika sifati|Качество графики
GPU acceleration|GPU tezlashtirish|Ускорение GPU
Voice waveform ring|Ovoz halqasi|Кольцо голоса
Show performance stats|Unumdorlikni ko‘rsatish|Показывать производительность
Animation speed|Animatsiya tezligi|Скорость анимации
Wake word|Uyg‘otish so‘zi|Слово активации
Microphone|Mikrofon|Микрофон
Hand gestures|Qo‘l ishoralari|Жесты рук
Camera|Kamera|Камера
Position|Joylashuvi|Положение
Opacity|Shaffoflik|Прозрачность
Hotkey|Tezkor tugma|Горячая клавиша
Version|Versiya|Версия
Quiet hours|Tinch soatlar|Тихие часы
Check for updates|Yangilanishni tekshirish|Проверить обновления
Mute / unmute microphone|Mikrofonni yoqish / o‘chirish|Вкл / выкл микрофон
Full screen|To‘liq ekran|Полный экран
Remote control (phone)|Telefondan boshqarish|Управление с телефона
Show the tour|Tanishtiruvni ko‘rsatish|Показать обзор
Type a page, setting or command|Sahifa, sozlama yoki buyruq yozing|Страница, настройка или команда
Nothing found|Hech narsa topilmadi|Ничего не найдено
Back|Orqaga|Назад
Next|Keyingi|Далее
Skip|O‘tkazib yuborish|Пропустить
Start|Boshlash|Начать
Talk or type|Gapiring yoki yozing|Говорите или печатайте
Ask Jarvis to open apps, read your screen or write documents. F4 mutes the microphone.|Jarvisdan dastur ochish, ekranni o‘qish yoki hujjat yozishni so‘rang. F4 mikrofonni o‘chiradi.|Просите Jarvis открыть программы, прочитать экран или написать документ. F4 выключает микрофон.
Find anything with Ctrl+K|Ctrl+K bilan hamma narsani toping|Всё находится через Ctrl+K
Pages, settings and commands are one search away.|Sahifalar, sozlamalar va buyruqlar bitta qidiruvda.|Страницы, настройки и команды в одном поиске.
Use your hands|Qo‘llaringizdan foydalaning|Управляйте руками
Hand Space in the left bar lets you browse files with the webcam.|Chap paneldagi Qo‘l maydonida fayllarni kamera orqali boshqarasiz.|«Пространство рук» слева позволяет работать с файлами через камеру."""

TABLE = {r[0]: {"uz": r[1], "ru": r[2]} for r in (line.split("|") for line in _T.splitlines())}
_lang = "en"


def tr(text):
    return TABLE.get(text, {}).get(_lang, text)


def _swap(w, key, value):
    src = w.property(key + "_src")
    if src is None or value != w.property(key + "_out"):
        src = value
    out = tr(src)
    if src in TABLE:
        w.setProperty(key + "_src", src)
        w.setProperty(key + "_out", out)
    return out


def retranslate(root):
    if root is None:
        return
    for w in [root, *root.findChildren(QWidget)]:
        if type(w).__name__ == "NavItem":
            w.label = _swap(w, "nav", w.label)
            w.update()
        elif isinstance(w, (QLabel, QAbstractButton)) and w.text():
            w.setText(_swap(w, "txt", w.text()))
        elif isinstance(w, QLineEdit) and w.placeholderText():
            w.setPlaceholderText(_swap(w, "ph", w.placeholderText()))


def set_language(win, code):
    global _lang
    _lang = code if code in LANGS else "en"
    patch_cfg(ui_lang=_lang)
    retranslate(win)


class _Overlay(QWidget):
    def __init__(self, win, width):
        super().__init__(win)
        self.win = win
        self.card = QFrame(self)
        self.card.setObjectName("card")
        self.card.setFixedWidth(width)
        self.card.setStyleSheet(
            f"#card{{background:#101722;border:1px solid {C.PRI};border-radius:18px}}"
            "QLabel{color:#eef4fb;background:transparent}"
            "QLineEdit{background:#182231;color:#eef4fb;border:0;border-radius:10px;padding:12px;font-size:15px}"
            "QListWidget{background:transparent;color:#cbd6e4;border:0;outline:0;font-size:13px}"
            "QListWidget::item{padding:9px 12px;border-left:3px solid transparent}"
            f"QListWidget::item:selected{{background:#1c293b;color:#ffffff;border-left:3px solid {C.PRI}}}"
            "QPushButton{background:#1c293b;color:#eef4fb;border:1px solid transparent;border-radius:9px;padding:8px 16px}"
            f"QPushButton:focus{{border-color:{C.PRI}}}")
        self.box = QVBoxLayout(self.card)
        self.box.setContentsMargins(18, 18, 18, 18)
        self.box.setSpacing(10)
        win.installEventFilter(self)
        self.hide()

    def open(self):
        self.setGeometry(self.win.rect())
        self.win._pause_scene(True)
        self.show()
        self.raise_()
        self._place()

    def shut(self):
        self.hide()
        self.win._pause_scene(False)

    def _place(self):
        self.card.adjustSize()
        self.card.move((self.width() - self.card.width()) // 2, max(20, self.height() // 6))

    def eventFilter(self, obj, ev):
        if obj is self.win and ev.type() == QEvent.Type.Resize and self.isVisible():
            self.setGeometry(self.win.rect())
            self._place()
        return False

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), QColor(0, 0, 0, 150))

    def mousePressEvent(self, e):
        if not self.card.geometry().contains(e.position().toPoint()):
            self.shut()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.shut()


def _toggle_sounds(win):
    from ui import uifx
    on = not uifx.enabled()
    uifx.set_enabled(on)
    if on:
        uifx.play("open")
    win._toast("UI sounds " + ("on" if on else "off"))


def _toggle_spin(win):
    on = not bool(read_cfg().get("border_spin", True))
    patch_cfg(border_spin=on)
    win._toast("Border light " + ("on" if on else "off"))


class Palette(_Overlay):
    def __init__(self, win, tour):
        super().__init__(win, 520)
        self.input = QLineEdit()
        self.list = QListWidget()
        self.list.setFixedHeight(340)
        self.box.addWidget(self.input)
        self.box.addWidget(self.list)
        self.input.textChanged.connect(self._fill)
        self.input.returnPressed.connect(self._run)
        self.input.installEventFilter(self)
        self.list.itemClicked.connect(lambda _: self._run())
        pages = (("Home", "home"), ("Chat", "chat"), ("Dashboard", "dashboard"), ("Phone", "phone"),
                 ("Smart Home", "smarthome"), ("Hand Space", "space"), ("Logs", "logs"))
        sets = (("General", "general"), ("Appearance", "appearance"), ("Voice & AI", "voice"),
                ("Gestures", "gestures"), ("Modules", "modules"), ("Face ID", "face"), ("Plugins", "plugins"),
                ("Nudges", "nudges"), ("Memory", "memory"), ("About", "about"))
        self.items = [((n,), lambda k=k: win._goto(k)) for n, k in pages]
        self.items += [(("Settings", n), lambda k=k: win.open_settings(k)) for n, k in sets]
        self.items += [(("Mute / unmute microphone",), lambda: win.toggle_mute()),
                       (("Full screen",), lambda: win.toggle_fullscreen()),
                       (("Remote control (phone)",), lambda: win.open_remote()),
                       (("Show the tour",), lambda: tour.begin()),
                       (("UI sounds on / off",), lambda: _toggle_sounds(win)),
                       (("Spinning border light on / off",), lambda: _toggle_spin(win))]
        self.items += [((n,), lambda c=c: set_language(win, c))
                       for n, c in (("English", "en"), ("O‘zbekcha", "uz"), ("Русский", "ru"))]
        self.shown = []

    def toggle(self):
        if self.isVisible():
            return self.shut()
        if getattr(self.win, "_locked", False) or self.win.modal.is_open():
            return
        self.input.setPlaceholderText(tr("Type a page, setting or command"))
        self.input.clear()
        self._fill("")
        self.open()
        self.input.setFocus()

    def _fill(self, text):
        words = text.casefold().replace("'", "‘").split()
        self.list.clear()
        self.shown = []
        for names, action in self.items:
            hay = " ".join([n, *TABLE.get(n, {}).values()][i] for n in names for i in range(1 + len(TABLE.get(n, {})))).casefold()
            if all(w in hay for w in words):
                self.list.addItem("  ›  ".join(tr(n) for n in names))
                self.shown.append(action)
        if not self.shown:
            self.list.addItem(tr("Nothing found"))
        self.list.setCurrentRow(0)

    def _run(self):
        row = self.list.currentRow()
        if 0 <= row < len(self.shown):
            self.shut()
            self.shown[row]()

    def eventFilter(self, obj, ev):
        if obj is getattr(self, "input", None) and ev.type() == QEvent.Type.KeyPress:
            step = {Qt.Key.Key_Down: 1, Qt.Key.Key_Up: -1}.get(ev.key())
            if step and self.list.count():
                self.list.setCurrentRow((self.list.currentRow() + step) % self.list.count())
                return True
            if ev.key() == Qt.Key.Key_Escape:
                self.shut()
                return True
            return False
        return super().eventFilter(obj, ev)


class Tour(_Overlay):
    STEPS = (("Talk or type", "Ask Jarvis to open apps, read your screen or write documents. F4 mutes the microphone."),
             ("Find anything with Ctrl+K", "Pages, settings and commands are one search away."),
             ("Use your hands", "Hand Space in the left bar lets you browse files with the webcam."))

    def __init__(self, win):
        super().__init__(win, 440)
        self.i = 0
        langs = QHBoxLayout()
        for name, code in (("English", "en"), ("O‘zbekcha", "uz"), ("Русский", "ru")):
            b = QPushButton(name)
            b.clicked.connect(lambda _=False, c=code: (set_language(win, c), self._show()))
            langs.addWidget(b)
        self.head, self.body, self.count = QLabel(), QLabel(), QLabel()
        self.head.setStyleSheet("font-size:20px;font-weight:700")
        self.body.setWordWrap(True)
        self.body.setFixedSize(404, 62)
        row = QHBoxLayout()
        self.skip, self.back, self.next = QPushButton(), QPushButton(), QPushButton()
        row.addWidget(self.count)
        row.addStretch()
        for b, fn in ((self.skip, self.finish), (self.back, lambda: self._step(-1)), (self.next, lambda: self._step(1))):
            b.clicked.connect(lambda _=False, f=fn: f())
            row.addWidget(b)
        self.box.addLayout(langs)
        for x in (self.head, self.body):
            self.box.addWidget(x)
        self.box.addLayout(row)

    def begin(self):
        self.i = 0
        self._show()
        self.open()
        self.next.setFocus()

    def _show(self):
        head, body = self.STEPS[self.i]
        self.head.setText(tr(head))
        self.body.setText(tr(body))
        self.count.setText(f"{self.i + 1} / {len(self.STEPS)}")
        self.skip.setText(tr("Skip"))
        self.back.setText(tr("Back"))
        self.back.setEnabled(self.i > 0)
        self.next.setText(tr("Start" if self.i == len(self.STEPS) - 1 else "Next"))

    def _step(self, d):
        if self.i + d >= len(self.STEPS):
            return self.finish()
        self.i = max(0, self.i + d)
        self._show()

    def finish(self):
        patch_cfg(tour_done=True)
        self.shut()

    def mousePressEvent(self, e):
        pass


def install(win):
    global _lang
    from ui.panels import SettingsPanel
    cfg = read_cfg()
    _lang = cfg.get("ui_lang", "en") if cfg.get("ui_lang") in LANGS else "en"

    if not getattr(SettingsPanel, "_i18n", False):
        show_page = SettingsPanel.show_page

        def translated_page(panel, key):
            show_page(panel, key)
            retranslate(panel)

        SettingsPanel.show_page = translated_page
        SettingsPanel._i18n = True

    goto, present = win._goto, win.modal.present

    def translated_goto(key):
        goto(key)
        retranslate(win.pages.currentWidget())

    def translated_present(content, *a, **k):
        present(content, *a, **k)
        retranslate(content)

    win._goto, win.modal.present = translated_goto, translated_present
    win.tour = Tour(win)
    win.palette_box = Palette(win, win.tour)
    sc = QShortcut(QKeySequence("Ctrl+K"), win)
    sc.activated.connect(win.palette_box.toggle)
    retranslate(win)

    def first_run():
        if getattr(win, "_boot_screen", None) or not win._ready or win._locked or win.modal.is_open():
            QTimer.singleShot(2000, first_run)
        else:
            win.tour.begin()

    if not cfg.get("tour_done"):
        QTimer.singleShot(1500, first_run)

#by ASDcuber
