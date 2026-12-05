# raw-photo-optimizer

Автоматизированный пайплайн для анализа сенсорных данных камеры и проявки RAW-файлов в JPEG через RawTherapee CLI. Сейчас измеренные калибровки PDR есть для Sony ILCE-6100 и Canon EOS R50; перед обработкой остальных камер необходимо добавить их калибровку.

Проект сочетает:

- анализ линейных данных сенсора через `rawpy`
- оценку экспозиции и динамического диапазона сцены
- вычисление PDR-потолка сенсора по ISO
- автоматическую генерацию индивидуального профиля `.pp3`
- обработку пакета RAW-файлов с CSV-логом и сохранением профилей по необходимости

## Что умеет проект

- анализировать EXIF: производитель и модель камеры, ISO, объектив
- читать статистику сырых данных до тоновых кривых и WB
- рассчитывать `mean_green`, `dynamic_range_ev`, `under_pct`, `over_pct`, `estimated_shift_ev`
- подбирать параметры проявки на основе `headroom_ratio` и `pdr_delta_ev`
- генерировать `.pp3`-профиль для каждого файла
- запускать пакетную обработку через RawTherapee
- сохранять CSV-отчёт по результатам съемки

## Архитектура проекта

Ниже приведена структура репозитория; релизные архивы содержат только файлы, необходимые для их распространения.

```text
raw-photo-optimizer/
├── README.md
├── README.ru.md
├── SKILL.md
├── .gitignore
├── .github/
│   └── workflows/
│       └── ci.yml
├── docs/
│   ├── architecture.md
│   ├── architecture.ru.md
│   ├── calibration.md
│   ├── calibration.ru.md
│   ├── camera-setup.md
│   ├── camera-setup.ru.md
│   ├── installation.md
│   ├── installation.ru.md
│   ├── troubleshooting.md
│   └── troubleshooting.ru.md
├── scripts/
│   ├── analyze_raw.py
│   ├── optimize_profile.py
│   ├── pdr_curve.py
│   ├── profile_paths.py
│   └── process_raw.py
├── templates/
│   ├── PP3/
│   │   ├── OpenClaw_a6100_Adobe.pp3
│   │   ├── OpenClaw_Base.pp3
│   │   └── ...
│   ├── DCP/  (для профилей пользователя)
│   ├── LCP/  (для профилей пользователя)
│   └── PDR/
│       └── sony_ilce_6100.json
├── tests/
│   ├── fixtures/
│   ├── test_analyze_raw.py
│   ├── test_pdr_curve.py
│   └── test_profile.py
├── examples/
│   ├── sample_raw/
│   └── sample_output/
├── test-output/
│   └── ...
├── release/
│   └── raw-photo-optimizer/
│       ├── SKILL.md
│       ├── scripts/
│       │   ├── analyze_raw.py
│       │   ├── optimize_profile.py
│       │   ├── pdr_curve.py
│       │   └── process_raw.py
│       └── templates/
│           └── OpenClaw_a6100_Adobe.pp3
└── .
```

## Принцип работы проекта

Разработка и релиз организованы по одной модели:

- `scripts/` — рабочая разработка
- `release/raw-photo-optimizer/` — чистый релизный bundle для skill-пакета
- `templates/` — базовые профили и вспомогательные данные
- `docs/` — описание методики, логики и эксплуатации

То есть проект сохраняет рабочую среду разработки, но одновременно поддерживает минимальный экспортный пакет для публикации и использования как skill.

## Требования

Отдельные релизные архивы содержат автономные программы для macOS, Linux и Windows на x64 и ARM64; Python для их запуска не нужен. Также доступен отдельный архив с исходными Python-скриптами. RawTherapee CLI и ExifTool устанавливаются отдельно. Инструкции для каждой системы и установка как skill: [Установка и первый запуск](docs/installation.ru.md).

Для запуска из исходного кода необходимы:

- Python 3.10+ (минимум, необходимый для используемого синтаксиса)
- `numpy`
- `rawpy`
- `exiftool` в `PATH`
- `rawtherapee-cli`

Установка зависимостей:

```bash
python3 -m pip install numpy rawpy
```

## Профили камер и объективов

Для каждой камеры создаётся JSON-файл калибровки в `templates/PDR/`. Поля `make` и `model` должны совпадать со значениями EXIF от ExifTool; в том же файле указываются базовое ISO, измеренные `pdr_points`, необязательные алиасы, имя базового PP3 и DCP. Поле `preferred_lcp` задаёт файл, если несколько LCP подходят одному объективу. Неизвестная или некалиброванная камера отклоняется — кривая другой камеры не используется как запасная.

Профили размещаются в `templates/PP3/`, `DCP/` и `LCP/`. DCP для камеры и LCP для объектива пользователь скачивает и предоставляет самостоятельно. Чтобы использовать другой корневой каталог с такой же структурой, задайте `RAW_PHOTO_PROFILES_DIR` или `CONFIG["general"]["profiles_dir"]`. Приоритет имеет совпадающий с EXIF-объективом `preferred_lcp`; иначе автоматически выбирается уникальное совпадение имени LCP. Если совпадения нет или оно неоднозначно, используется режим RawTherapee `lfauto`.

**Файлы DCP и LCP не публикуются в репозитории по лицензионным соображениям.** Получите их самостоятельно у производителя камеры или объектива, среди профилей установленного RawTherapee либо через [Adobe DNG Converter по инструкции RawPedia](https://rawpedia.pixls.us/how_to_get_lcp_and_dcp_profiles/), соблюдая условия источника. Для отдельных моделей профили могут отсутствовать. Добавьте файлы локально в `templates/DCP/` и `templates/LCP/`; каталоги хранятся в Git, а файлы этих форматов игнорируются.

В поставляемых PDR JSON для Sony и Canon указаны конкретные DCP, а для Canon также предпочтительный LCP. Установите файлы с указанными именами или измените соответствующий JSON: удалите `dcp_profile` для использования RawTherapee `(embedded)` и удалите `preferred_lcp`, если профиль недоступен. Иначе отсутствие настроенного файла может вызвать ошибку. Режим `lfauto` не гарантирует наличия коррекции в Lensfun.

Пошаговая инструкция по EXIF, таблице ISO/PDR, источникам DCP/LCP и проверке результата: [Настройка камеры и объективов](docs/camera-setup.ru.md).

При обработке каталога поддерживаются распространённые расширения RAW: ARW, CR2/CR3, DNG, NEF/NRW, ORF, PEF, RAF, RW2, SRW и X3F. Анализ чёрного уровня и зелёного канала работает по полной CFA-матрице камеры, а не только по Bayer-матрице 2×2.

## Использование

Запуск полной обработки каталога RAW:

```bash
python3 scripts/process_raw.py /path/to/raw /path/to/output
```

Обработка одного RAW-файла:

```bash
python3 scripts/process_raw.py /path/to/raw/DSC01900.ARW /path/to/output
```

С сохранением `.pp3` рядом с файлом и CSV-отчётом:

```bash
python3 scripts/process_raw.py /path/to/raw /path/to/output --keep --log
```

Варианты преобразования в чёрно-белый режим (указывайте только один):

```bash
python3 scripts/process_raw.py /path/to/raw /path/to/output -BW       # микшер каналов
python3 scripts/process_raw.py /path/to/raw /path/to/output --BW_AVG  # усреднённое обесцвечивание
python3 scripts/process_raw.py /path/to/raw /path/to/output --BW_LAB  # через коррекцию цветности Luminance Curve
```

Для отдельного анализа одного файла:

```bash
python3 scripts/analyze_raw.py DSC01900.ARW
```

## Основные модули

- `scripts/analyze_raw.py` — EXIF и анализ линейных данных сенсора
- `scripts/pdr_curve.py` — кривая PDR и интерполяция по ISO
- `scripts/optimize_profile.py` — генерация параметров `.pp3` и запись итоговых значений
- `scripts/process_raw.py` — оркестратор пайплайна, пакетная обработка, логирование

## Логика принятия решений

Pipeline использует не “магические” фиксированные пороги, а измеряемые характеристики сенсора:

- `mean_green` — оценка общей экспозиции
- `dynamic_range_ev` — динамический диапазон сцены
- `headroom_ratio` — отношение DR сцены к потолку сенсора на текущем ISO
- `pdr_delta_ev` — потеря PDR относительно базового ISO

На основе этих метрик выбираются:

- экспокоррекция
- DRC Amount / Anchor / Contrast
- Highlight Recovery
- Shadow Lift
- шумоподавление
- коррекция объектива и CA

## Release bundle

В репозитории локальный релизный bundle находится в:

```text
release/raw-photo-optimizer/
├── SKILL.md
├── scripts/
│   ├── analyze_raw.py
│   ├── optimize_profile.py
│   ├── pdr_curve.py
│   └── process_raw.py
└── templates/
    └── OpenClaw_a6100_Adobe.pp3
```

Существующий релизный bundle поддерживается отдельно. Файлы DCP/LCP пользователи получают самостоятельно; в Git они не публикуются.

## Документация

- [README.md](README.md)
- [docs/architecture.md](docs/architecture.md)
- [docs/calibration.md](docs/calibration.md)
- [docs/camera-setup.md](docs/camera-setup.md)
- [docs/installation.md](docs/installation.md)
- [docs/troubleshooting.md](docs/troubleshooting.md)
- [docs/architecture.ru.md](docs/architecture.ru.md)
- [docs/calibration.ru.md](docs/calibration.ru.md)
- [docs/camera-setup.ru.md](docs/camera-setup.ru.md)
- [docs/installation.ru.md](docs/installation.ru.md)
- [docs/troubleshooting.ru.md](docs/troubleshooting.ru.md)

## Важно

Текущая калибровка обработки рассчитана на Sony ILCE-6100 и RawTherapee. Конфигурация поддерживает другие марки, модели и объективы после добавления отдельных PDR-калибровок и соответствующих профилей.
