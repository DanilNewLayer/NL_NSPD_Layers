# Публикация NL_NSPD_Layers в QGIS Plugins

## 1. Что уже должно быть в репозитории

- публичный GitHub-репозиторий;
- исходники плагина в корне репозитория;
- `metadata.txt` с заполненными `homepage`, `repository`, `tracker`;
- `README.md` с английским описанием;
- `LICENSE` (GPL-2.0);
- `CHANGELOG.md`;
- `icon.png`;
- тег версии и GitHub Release с ZIP.

Текущие ссылки:

```text
https://github.com/DanilNewLayer/NL_NSPD_Layers
https://github.com/DanilNewLayer/NL_NSPD_Layers/issues
```

Перед отправкой убедитесь, что репозиторий создан, публичен и ссылки открываются.

## 2. Сборка ZIP

ZIP для QGIS должен содержать одну верхнюю папку `NL_NSPD_Layers`
с `metadata.txt` и `__init__.py` внутри.

```powershell
cd "C:\Users\62209\OneDrive\Documents\deepseek-harness\default-workspace\NL_NSPD_Layers"

$stage = Join-Path $env:TEMP "NL_NSPD_Layers"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Path $stage | Out-Null
Get-ChildItem -Force | Where-Object {
    $_.Name -notin @(".git", ".github", ".gitignore", "__pycache__", "build")
} | ForEach-Object {
    Copy-Item $_.FullName -Destination $stage -Recurse -Force
}
Compress-Archive -Path $stage -DestinationPath "..\NL_NSPD_Layers-1.0.0.zip" -Force
```

Проверьте, что в ZIP нет `__pycache__`, `.pyc`, `.git` и `.zip`.

## 3. Загрузка в QGIS Plugins

1. Откройте <https://plugins.qgis.org/plugins/add/>.
2. Войдите в аккаунт QGIS Plugins.
3. Выберите `NL_NSPD_Layers-1.0.0.zip`.
4. Заполните описание, если оно не подтянулось из `metadata.txt`.
5. Подтвердите чек-лист:
   - структура ZIP корректна;
   - репозиторий не пуст и содержит тот же код;
   - есть английское описание;
   - ссылки `homepage`, `tracker`, `repository` публичны;
   - версия протестирована в QGIS;
   - email актуален.
6. Отправьте плагин на проверку.

## 4. Проверка перед отправкой

- `metadata.txt` версии `1.0.0`;
- `description` и `about` на английском;
- `email=newlayer@ro.ru`;
- `qgisMinimumVersion=3.22`;
- ZIP меньше 25 МБ;
- в ZIP есть `certs/`, `assets/`, `docs/screenshots/`;
- плагин загружается в QGIS 3.38+;
- меню `Модули newlayer.ru → NL_NSPD_Layers`;
- мост отвечает на `GetCapabilities`;
- WMS-слой добавляется в проект.
