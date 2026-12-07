# NL_NSPD_Layers — слои НСПД в QGIS

**English summary.** NL_NSPD_Layers adds NSPD/EGRN WMS layers to QGIS
through a local bridge that substitutes the User-Agent and Referer required
by `nspd.gov.ru`. It includes EGRN parcels, capital construction objects,
administrative boundaries, protected zones, territorial zoning, natural
areas, heat maps and base maps, and can install the bundled Ministry of
Digital Development certificates.

Плагин для загрузки слоёв [НСПД](https://nspd.gov.ru) в QGIS:
участки ЕГРН, объекты капитального строительства, административные
границы, ЗОУИТ, зонирование, природные территории, тепловые карты
и карты-основы (ЕЭКО, ортофотопланы, ДЗЗ).

- GitHub: <https://github.com/DanilNewLayer/NL_NSPD_Layers>
- Меню: **Модули → Модули newlayer.ru → NL_NSPD_Layers**.

![Главное окно](docs/screenshots/main.png)

## Зачем нужен «мост»

Периметр `nspd.gov.ru` отдаёт **403 Forbidden**, если в `User-Agent`
встречается токен `QGIS`, и требует заголовок `Referer`. QGIS всегда
добавляет `QGIS/<версия>/<ОС>` к User-Agent, поэтому напрямую WMS-слои
не открываются.

Плагин поднимает локальный HTTP-мост `http://127.0.0.1:8899/nspd/...`:

1. ходит на `https://nspd.gov.ru` с браузерным User-Agent и Referer;
2. переписывает в ответах ссылки `nspd.gov.ru` на адрес моста;
3. исправляет кодировку XML (сервер объявляет UTF-8, а отдаёт cp1251);
4. подставляет GetCapabilities для карт-основ `36344` и `36345`.

Для QGIS слой выглядит как обычный WMS на `127.0.0.1`: работают стили,
легенда, GetFeatureInfo и экспорт в PDF.

## Установка

Требуется QGIS 3.22+. Установка сертификатов Минцифры реализована для
Windows; сами WMS-слои работают в QGIS на любой ОС.

### Из официального репозитория QGIS

Плагин опубликован в [официальном репозитории QGIS](https://plugins.qgis.org/plugins/NL_NSPD_Layers/).
В QGIS откройте **Модули → Управление модулями…**, найдите
`NL_NSPD_Layers` и нажмите **Установить**.

### Из GitHub Releases

1. Скачайте `NL_NSPD_Layers.zip` из [последнего релиза](https://github.com/DanilNewLayer/NL_NSPD_Layers/releases/latest).
2. QGIS → **Модули → Управление модулями… → Установить из ZIP**.
3. Включите **NL_NSPD_Layers**.

### Локально из ZIP

1. QGIS → **Модули → Управление модулями… → Установить из ZIP**.
2. Выберите `NL_NSPD_Layers-1.0.0.zip`.
3. Включите **NL_NSPD_Layers**.
4. Пункт появится в меню **Модули → Модули newlayer.ru** и на панели.

## Использование

- В окне отметьте нужные группы и слои.
- **Добавить отмеченные слои** создаёт WMS в группе `NL_NSPD_Layers`.
- **Сертификаты Минцифры** — установка трёх сертификатов из `certs/`
  в хранилище текущего пользователя (`CurrentUser\Root` и `CurrentUser\CA`).
- **Из папки…** — установка сертификатов из произвольной папки.
- **Проверить доступ** — запрос GetCapabilities через мост.

Мост поднимается при загрузке плагина на порту 8899; если порт занят,
берётся следующий свободный.

## Карты-основы

| Слой | ID | Покрытие |
|---|---|---|
| ЕЭКО (основной слой) | 36347 | вся РФ |
| ЕЭКО (ортофото) | 36346 | вся РФ |
| ЕЭКО (для печати) | 36280 | вся РФ |
| ДЗЗ. Российская Федерация | 36067 | вся РФ |
| Ортофотопланы 2000 | 36344 | отдельные территории |
| Ортофотопланы 10000 | 36345 | отдельные территории |

Вне зоны покрытия ортофотопланы отдают прозрачный тайл — это нормально.

## Оформление

Окно оформлено в фирменном стиле мастерской «Новый слой»:
красная шапка `#C8321A`, логотип со ссылкой на
[newlayer.ru](https://newlayer.ru/), светлая/тёмная тема QGIS
и подпись в правом нижнем углу.

## Ограничения

- Мост должен быть запущен, иначе слои на `127.0.0.1` не откроются.
- Часть подписей и производных слоёв сайта не публикуется отдельным WMS.
- Слой `36327` на сервере отдаёт 404 и исключён из каталога.

## Структура

```text
NL_NSPD_Layers/
├── __init__.py
├── plugin.py             # меню, панель, жизненный цикл
├── dialog.py             # фирменное окно
├── bridge.py             # локальный WMS-мост
├── catalog.py            # каталог слоёв
├── certs.py              # установка сертификатов
├── config.py             # константы
├── ui.py                 # QSS и фирменные элементы
├── assets/               # логотип и стрелки
├── certs/                # сертификаты Минцифры
├── docs/screenshots/     # скриншот окна
├── metadata.txt
├── CHANGELOG.md
├── LICENSE
└── README.md
```

## Лицензия

GPL-2.0. См. [LICENSE](LICENSE).

## Автор

Данил Марзаев, главный архитектор проектов Градостроительной мастерской
«Новый слой» · [newlayer.ru](https://newlayer.ru/) ·
[newlayer@ro.ru](mailto:newlayer@ro.ru)

