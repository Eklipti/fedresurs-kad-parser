## Парсер данных о банкротстве (Федресурс и КАД)

Асинхронный скрапер для автоматизированного сбора данных о делах о банкротстве. Скрипт принимает список ИНН из Excel-файла, извлекает номера дел с портала [Федресурс](https://fedresurs.ru/), затем находит последние судебные акты по этим делам в [Картотеке арбитражных дел (КАД)](https://kad.arbitr.ru/). Результаты сохраняются в PostgreSQL.

> Проект выполнялся в качестве тестового задания.

## Стек
- **Язык**: Python 3.13
- **Скрапинг**: Playwright, BeautifulSoup4
- **База данных**: PostgreSQL 15, SQLAlchemy 2.0, psycopg2-binary
- **Инфраструктура**: Docker, Docker Compose

## Структура проекта

```text
fedresurs-kad-parser/
├── data/
│   └── test_data.xlsx           # Тестовый файл с ИНН
├── db/
│   ├── database.py              # Настройки SQLAlchemy и CRUD операции
│   └── init.sql                 # SQL-скрипт инициализации таблиц
├── parser/
│   ├── excel.py                 # Логика извлечения ИНН из .xlsx
│   └── fedresurs_kadarbitr.py   # Асинхронные парсеры (Playwright/bs4)
├── .env.example                 # Пример переменных окружения
├── docker-compose.yml           # Конфигурация контейнеров
├── Dockerfile                   # Сборка образа приложения с Xvfb
├── main.py                      # Главный процесс-оркестратор
└── requirements.txt             # Зависимости
```

## Установка и запуск

### Подготовка

Склонируйте репозиторий и перейдите в папку проекта:

```bash
git clone https://github.com/Eklipti/fedresurs-kad-parser.git
cd fedresurs-kad-parser
```

Создайте файл конфигурации `.env` на основе примера:

```bash
cp .env.example .env
```

### Запуск через Docker (рекомендуется)

Убедитесь, что у вас установлены Docker и Docker Compose. Запустите сборку и старт сервисов (БД и парсера):

```bash
docker-compose up --build -d
```

## Проверка работоспособности

В репозитории есть тестовый файл: `data/test_data.xlsx`.

1. После `docker-compose up -d` скрипт автоматически подхватит `test_data.xlsx` из примонтированной папки.
2. Откройте логи контейнера:

```bash
docker logs -f parser_app
```

3. Дождитесь сообщения `[Main] Конвейер успешно завершил работу.`
4. Проверьте результаты в базе данных (подключитесь к PostgreSQL из `.env`):
   - `SELECT * FROM parsing_status;` — статусы обработки ИНН
   - `SELECT * FROM subjects_case_numbers;` — данные с Федресурса
   - `SELECT * FROM subjects_reason_bankruptcy;` — документы из КАД

## Лицензия

Лицензия [MIT](LICENSE). Copyright (c) 2026 Eklipti.