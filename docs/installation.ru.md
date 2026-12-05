# Установка и первый запуск

## Интерактивные установщики

Запустите самостоятельный установщик для своей ОС (клонировать репозиторий не нужно):

#### macOS

```bash
curl -fsSL https://raw.githubusercontent.com/realicegsm/raw-photo-optimizer/generalized-camera-lens-release/install-macos.sh | bash
```

#### Linux / WSL2

```bash
curl -fsSL https://raw.githubusercontent.com/realicegsm/raw-photo-optimizer/generalized-camera-lens-release/install-linux.sh | bash
```

#### Windows (native)

Выполните в PowerShell:

```powershell
iex (irm https://raw.githubusercontent.com/realicegsm/raw-photo-optimizer/generalized-camera-lens-release/install-windows.ps1)
```

Также можно запустить соответствующий файл из checkout проекта. Выберите CLI, skill агента или оба варианта: установщик определит x64/ARM64, скачает подходящий архив последнего релиза GitHub и проверит SHA-256. Недостающие зависимости устанавливаются после подтверждения: через Homebrew на macOS, apt/dnf/pacman на Debian/Ubuntu, Fedora или Arch и WinGet на Windows. Может понадобиться подтверждение администратора. При отсутствии пакетного менеджера следуйте подсказкам. Для Linux требуется glibc 2.35 или новее.

На Windows установщик ищет RawTherapee по зарегистрированному пути, в `PATH` и стандартных каталогах установки. Если найдено несколько незарегистрированных установок, выберите нужную из списка.

CLI устанавливается в `~/.local/share/raw-photo-optimizer` на macOS/Linux или `%LOCALAPPDATA%\raw-photo-optimizer` на Windows; установщик предложит добавить команду в пользовательский PATH. Skill устанавливается один раз в `~/.agents/skills/raw-photo-optimizer`. Установщик обнаруживает GitHub Copilot, Claude Code, OpenAI Codex, Gemini CLI, Cursor, OpenClaw и Hermes по стандартным каталогам конфигурации в домашней директории и показывает меню с отметками: вводите номера для переключения выбора, затем нажмите Enter. Для выбранных агентов создаются ссылки на общий skill в их каталогах `skills`. Нестандартные домашние каталоги и рабочие пространства агентов не обнаруживаются. На Windows при невозможности создать символическую ссылку установщик попробует создать junction.

Если входной и выходной пути не указаны, программа использует `Documents/Raw` и `Documents/Raw/Processed` в домашнем каталоге текущего пользователя. Это именно каталог `Documents` в домашней папке, а не перенесённая системная папка документов. Если указан только входной путь, выходной по-прежнему находится в домашнем каталоге; для других расположений укажите оба пути. Входной каталог необходимо создать заранее.

Обновление существующей установки и команды требует подтверждения; их резервные копии сохраняются, как и файлы в `templates/`. Резервные копии skills хранятся в `.raw-photo-optimizer-backups` рядом с соответствующим каталогом `skills`, вне области поиска агентов. Существующие skills агентов заменяются только с подтверждения и сохраняются в резервных копиях; их шаблоны автоматически не объединяются. Установленный runner настраивает `RAWTHERAPEE_BIN` и PATH для ExifTool. DCP/LCP нужно получить самостоятельно, как описано ниже.

## Релизные архивы

Скачайте архив для своей операционной системы и архитектуры со [страницы релизов](https://github.com/realicegsm/raw-photo-optimizer/releases). Доступны отдельные автономные сборки для macOS, Linux и Windows на x64 и ARM64; Python для их запуска не требуется. RawTherapee CLI и ExifTool устанавливаются отдельно. Это консольная программа, не графическое приложение.

Отдельный архив `raw-photo-optimizer-v0.3-python.zip` содержит Python-скрипты без бинарников. Для него нужны Python 3.10+ и совместимые `numpy` и `rawpy`; инструкция по установке находится внутри архива.

Распакуйте архив целиком и сохраняйте общую структуру: исполняемые файлы находятся в `bin/<платформа>/`, а общие профили — в `templates/`. Не перемещайте отдельный исполняемый файл без остальных каталогов. Ниже приведены команды для терминала; пути к своим файлам необходимо заменить.

Лицензии упакованных компонентов находятся в `third-party-licenses/`, исходные тексты rawpy, LibRaw и вспомогательных библиотек — в `third-party-sources/`.

### macOS

1. Установите [RawTherapee](https://rawtherapee.com/downloads/) и [ExifTool](https://exiftool.org/). С Homebrew:

   ```bash
   brew install --cask rawtherapee
   brew install exiftool
   ```

2. Распакуйте архив и откройте его каталог. В примере используется Apple Silicon; для Intel выберите `raw-photo-optimizer-v0.3-macos-x64.zip`:

   ```bash
   unzip raw-photo-optimizer-v0.3-macos-arm64.zip
   cd raw-photo-optimizer
   ```

3. Проверьте ExifTool и задайте путь к RawTherapee CLI. Скрипт по умолчанию использует `/usr/local/bin/rawtherapee-cli`, а не ищет CLI в `PATH`:

   ```bash
   exiftool -ver
   command -v rawtherapee-cli
   export RAWTHERAPEE_BIN="$(command -v rawtherapee-cli)"
   "$RAWTHERAPEE_BIN" -v
   ```

   Если CLI не найден, укажите его полный путь вручную, например `/Applications/RawTherapee.app/Contents/MacOS/rawtherapee-cli`. `-v` показывает справку и версию, но может возвращать ненулевой код.

4. Выберите `bin/macos-arm64/raw-photo-optimizer` для Apple Silicon или `bin/macos-x64/raw-photo-optimizer` для Intel. Пример для Apple Silicon:

   ```bash
   ./bin/macos-arm64/raw-photo-optimizer --help
   ./bin/macos-arm64/raw-photo-optimizer "/path/to/test-copy.raw" "/path/to/output" --keep --log
   ```

   Сборка не нотариально заверена Apple; macOS может предупредить о неизвестном разработчике.

### Linux

1. Установите RawTherapee CLI и ExifTool. Например, в Ubuntu:

   ```bash
   sudo apt update
   sudo apt install rawtherapee libimage-exiftool-perl unzip
   ```

2. Распакуйте архив TGZ, проверьте зависимости и задайте путь CLI. В примере используется x64; для ARM64 выберите `raw-photo-optimizer-v0.3-linux-arm64.tgz`:

   ```bash
   tar -xzf raw-photo-optimizer-v0.3-linux-x64.tgz
   cd raw-photo-optimizer
   exiftool -ver
   command -v rawtherapee-cli
   export RAWTHERAPEE_BIN="$(command -v rawtherapee-cli)"
   "$RAWTHERAPEE_BIN" -v
   ```

   Если CLI не находится, укажите его полный путь в `RAWTHERAPEE_BIN`. Повторяйте `export` в каждом новом терминале.

3. Выберите `bin/linux-x64/raw-photo-optimizer` для x86-64 или `bin/linux-arm64/raw-photo-optimizer` для ARM64. Пример для x86-64:

   ```bash
   ./bin/linux-x64/raw-photo-optimizer --help
   ./bin/linux-x64/raw-photo-optimizer "/path/to/test-copy.raw" "/path/to/output" --keep --log
   ```

   Сборки создаются на Ubuntu 22.04 с glibc 2.35; совместимость со всеми дистрибутивами не гарантируется. Если при распаковке потеряно разрешение на выполнение, задайте его выбранному файлу через `chmod +x`.

### Windows

1. Установите [RawTherapee](https://rawtherapee.com/downloads/) и [ExifTool](https://exiftool.org/). Добавьте каталог ExifTool в `PATH` и убедитесь, что исполняемый файл называется `exiftool.exe`. Устанавливайте версии, совместимые с вашей системой.
2. В PowerShell распакуйте архив и откройте его каталог. В примере используется x64; для ARM64 выберите `raw-photo-optimizer-v0.3-windows-arm64.zip`:

   ```powershell
   Expand-Archive .\raw-photo-optimizer-v0.3-windows-x64.zip -DestinationPath .
   Set-Location .\raw-photo-optimizer
   Get-Command exiftool
   $env:RAWTHERAPEE_BIN = "C:\Program Files\RawTherapee\rawtherapee-cli.exe"
   & $env:RAWTHERAPEE_BIN -v
   ```

   Путь к CLI является примером: проверьте его для своей установки. Переменная действует в текущем окне PowerShell.
3. Выберите `bin\windows-x64\raw-photo-optimizer.exe` для x64 или `bin\windows-arm64\raw-photo-optimizer.exe` для ARM64. Пример для x64:

   ```powershell
   .\bin\windows-x64\raw-photo-optimizer.exe --help
   .\bin\windows-x64\raw-photo-optimizer.exe "C:\path\to\test-copy.raw" "C:\path\to\output" --keep --log
   ```

   Исполняемые файлы не подписаны издательским сертификатом; Windows может показать предупреждение.

## Профили и проверка результата

В `templates/PDR/` поставляются измерения Sony ILCE-6100 и Canon EOS R50. Для другой камеры создайте PDR JSON по инструкции [Настройка камеры и объективов](camera-setup.ru.md). DCP и LCP не публикуются по лицензионным соображениям: получите их самостоятельно и положите в `templates/DCP/` и `templates/LCP/`.

В поставляемых PDR JSON указаны конкретные файлы DCP, а для Canon также LCP. Установите файлы под указанными именами или измените JSON: удалите `dcp_profile` для `(embedded)` и недоступный `preferred_lcp` для автоматического поиска. `lfauto` не гарантирует наличия коррекции. Источники профилей и порядок настройки описаны в указанной инструкции.

Для проверки используйте **копию** RAW: `--keep` записывает PP3 рядом с ним и может перезаписать существующий sidecar. Откройте JPEG и проверьте `status` и `reason` в CSV-отчёте. Код завершения программы сам по себе не подтверждает успех каждого файла.

## Архив с Python-скриптами

Архив с Python-скриптами не содержит `bin/` и установленных зависимостей. После распаковки используйте Python 3.10+ и установите `numpy` и `rawpy` для вашей ОС и архитектуры. Для macOS или Linux:

```bash
unzip raw-photo-optimizer-v0.3-python.zip
cd raw-photo-optimizer
python3 -m venv "$HOME/.venvs/raw-photo-optimizer"
source "$HOME/.venvs/raw-photo-optimizer/bin/activate"
python -m pip install -r requirements.txt
export RAWTHERAPEE_BIN="/path/to/rawtherapee-cli"
python scripts/process_raw.py "/path/to/test-copy.raw" "/path/to/output" --keep --log
```

В Windows PowerShell распакуйте ZIP, откройте каталог `raw-photo-optimizer` и выполните:

```powershell
py -3 -m venv "$env:USERPROFILE\.venvs\raw-photo-optimizer"
& "$env:USERPROFILE\.venvs\raw-photo-optimizer\Scripts\python.exe" -m pip install -r requirements.txt
$env:RAWTHERAPEE_BIN = "C:\Program Files\RawTherapee\rawtherapee-cli.exe"
& "$env:USERPROFILE\.venvs\raw-photo-optimizer\Scripts\python.exe" scripts/process_raw.py "C:\path\to\test-copy.raw" "C:\path\to\output" --keep --log
```

Укажите фактический путь к RawTherapee CLI в `RAWTHERAPEE_BIN` и убедитесь, что ExifTool доступен в `PATH`. Доступность зависимостей зависит от ОС и архитектуры.

## Установка как skill для агента

После распаковки весь каталог `raw-photo-optimizer`, включая `SKILL.md`, `templates/`, `scripts/` и `bin/` при использовании автономной сборки, можно разместить в каталоге skills, который поддерживает ваш агент. Например, для рабочего пространства VS Code — `.github/skills/raw-photo-optimizer/`. Проверьте, что файл находится непосредственно по пути `.github/skills/raw-photo-optimizer/SKILL.md`; каталог назначения не должен содержать дополнительный вложенный `raw-photo-optimizer/`.

Откройте рабочее пространство в агенте и запросите использование skill `raw-photo-optimizer`, указав входной RAW или каталог и отдельный выходной каталог. Агенту должны быть доступны ExifTool, RawTherapee, переменная `RAWTHERAPEE_BIN` и подходящий файл из `bin/` либо Python с установленными зависимостями. Если агент работает в контейнере или на удалённом компьютере, зависимости и нужная сборка либо Python-окружение должны быть доступны именно там. Расположение и способы подключения skills зависят от агента: см. его документацию.

## Разработка из исходного кода

Для актуальной ветки разработки вместо архива:

```bash
git clone --branch generalized-camera-lens-release https://github.com/realicegsm/raw-photo-optimizer.git
cd raw-photo-optimizer
python3 -m venv "$HOME/.venvs/raw-photo-optimizer"
source "$HOME/.venvs/raw-photo-optimizer/bin/activate"
python -m pip install numpy rawpy
python scripts/process_raw.py "/path/to/test-copy.raw" "/path/to/output" --keep --log
```

Для исходного кода нужен Python 3.10+ и совместимые версии зависимостей. Настройка RawTherapee, ExifTool и профилей такая же; в PowerShell создание и активация окружения выполняются командами `py -3 -m venv .venv` и `.\.venv\Scripts\Activate.ps1`. См. также [Troubleshooting](troubleshooting.ru.md).
