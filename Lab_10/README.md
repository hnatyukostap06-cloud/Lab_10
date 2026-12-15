# Інтернет-магазин — лабораторна робота №10

Production-oriented Python-проєкт для варіанта 3: каталог товарів із CRUD-операціями, пошуком, фільтрацією, пагінацією, статистикою та атомарною покупкою зі списанням залишку.

## Продовження попередніх лабораторних

У наданих матеріалах є зміна предметної області. Звіт ЛР1 позначений як варіант 3, але описує банківські рахунки; у методичці ЛР1 банківські рахунки наведені як варіант 4. Звіт ЛР2 також описує рахунки й позначений варіантом 3. Тому не стверджуємо, що ЛР1–2 є тим самим проєктом інтернет-магазину. У звітах ЛР3–6 уже описано варіант 3 — інтернет-магазин; саме цей проєкт продовжується в ЛР10.

API зберігає дані магазину (назва товару, категорія через зовнішній ключ, ціна та залишок); модулі ЛР9 продовжують аналітичний каталог з SKU, назвою, категорією, ціною та кількістю. Напрацювання етапів, які стосуються магазину:

- ЛР №3–5 — потокова обробка товарів, OOP-модель магазину, перевірка даних і файловий імпорт/експорт.
- ЛР №6 — тестування предметної логіки магазину.
- ЛР №7 — SQLAlchemy, SQLite і persistence/repository layer.
- ЛР №8 — FastAPI REST API, CRUD, пагінація та покупка.
- ЛР №9 — NumPy-аналітика, benchmark, профілювання, кеш статистики та паралельні приклади.
- ЛР №10 — installable package, конфігурація через environment, Docker і GitHub Actions CI.

Архітектура API: `FastAPI → ProductService → ProductRepository → SQLAlchemy/SQLite`. Збережено зв’язок категорій і товарів із ЛР7, зовнішній ключ перевіряється SQLite, а обмеження БД не дозволяють від’ємні ціну чи залишок. Запити репозиторію формуються через SQLAlchemy з bind-параметрами; покупка виконується атомарним умовним `UPDATE` у транзакції. Попередні оптимізаційні модулі ЛР9 залишені в `src/online_store`.

## Структура

```text
Lab_10/
├── .github/
│   └── workflows/
│       └── ci.yml
├── src/
│   ├── store_api/       # REST API, database, config, models, repositories, services
│   └── online_store/    # аналітика, profiling і benchmark-оптимізації ЛР9
├── tests/
│   ├── test_api.py
│   ├── test_production.py
│   └── test_store.py
├── migrations/
│   ├── versions/
│   │   └── 001_initial_store_schema.py
│   ├── env.py
│   ├── README.md
│   └── script.py.mako
├── alembic.ini
├── compose.yaml
├── Dockerfile
├── .dockerignore
├── .env.example
├── .gitignore
├── LICENSE
├── pyproject.toml
├── README.md
```

## Вимоги

- Python 3.11 або новіший.
- Docker Engine/Desktop — для контейнерного запуску.

## Встановлення та локальний запуск

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev,charts]"
Copy-Item .env.example .env
python -m store_api
# або встановлена console-команда:
online-store
```

API працює на `http://localhost:8000`; інтерактивна документація — `/docs`, альтернативна — `/redoc`, health endpoint — `/health`.

## Автор

- Студент: Гнатюк Остап
- Група: ФеП-31

Для встановлення лише production-залежностей використовуйте `python -m pip install .`. NumPy входить до основних залежностей, бо модулі продовження ЛР9 його використовують; `matplotlib` потрібен лише для побудови графіків і встановлюється extra-групою `charts`.

## Конфігурація та secrets

Скопіюйте `.env.example` у `.env` для локальної розробки. Pydantic Settings читає `.env` і змінні середовища процесу. Змінні середовища мають пріоритет над значеннями з `.env`.

| Змінна | Типове значення | Призначення |
|---|---|---|
| `APP_NAME` | `Online Store API` | Назва API у OpenAPI |
| `ENVIRONMENT` або `APP_ENV` | `development` | Середовище запуску |
| `DATABASE_URL` | `sqlite+aiosqlite:///./store.db` | URL асинхронної БД |
| `LOG_LEVEL` | `INFO` | Рівень журналювання |
| `LOW_STOCK_THRESHOLD` | `5` | Поріг залишку для відбору дефіцитних товарів |

Файл `.env` і локальна SQLite-база виключені через `.gitignore`. `.env.example` містить лише нешкідливі значення-приклади. Не додавайте паролі, токени, ключі чи реальні credentials у Git, README або Docker image; для CI використовуйте GitHub Actions Secrets.

## Схема БД і міграції

Для чистої БД застосуйте Alembic-міграції командою `alembic upgrade head`; Alembic використовує той самий `DATABASE_URL` із середовища або `.env` і адаптує SQLite URL для синхронного migration runner. Таблиця товарів має зовнішній ключ на категорію та DB-обмеження невід’ємної ціни й залишку. Під час локального старту застосунок також створює відсутні таблиці для зручності розробки.

## REST API

| Метод | Endpoint | Призначення |
|---|---|---|
| `GET` | `/health` | Стан застосунку та назва середовища |
| `GET` | `/categories` | Перелік категорій |
| `GET` | `/categories/{category_id}/products` | Товари категорії |
| `GET` | `/categories/{category_id}/statistics` | Кешована статистика категорії |
| `GET`, `POST` | `/products` | Пошук/фільтрація/пагінація та створення товару |
| `GET` | `/products/low-stock` | Товари з залишком не вище заданого порогу |
| `GET`, `PATCH`, `DELETE` | `/products/{product_id}` | Читання, зміна та видалення товару |
| `POST` | `/products/{product_id}/purchase` | Атомарна покупка зі зменшенням залишку |
| `POST` | `/products/batch` | Паралельне отримання кількох товарів через API |
| `GET` | `/products/statistics` | Загальна статистика каталогу |
| `GET` | `/docs`, `/redoc` | Swagger UI та ReDoc |

Для `GET /products` підтримуються параметри `category_id`, `search`, `min_price`, `max_price`, `sort_by`, `sort_order`, `page` і `page_size`. Пошук працює за назвою та числовим ID. `GET /products/low-stock` використовує `LOW_STOCK_THRESHOLD` або явний параметр `threshold`. Схеми запитів і відповідей описані в OpenAPI.

## Перевірки та build package

Команди для локального запуску quality gates (у цьому репозиторії вони виконуються також у GitHub Actions):

```powershell
ruff check .
ruff format --check .
mypy src
pytest -v
python -m build
```

Після `python -m build` у `dist/` мають бути wheel і sdist. Щоб перевірити саме зібраний wheel в окремому середовищі:

```powershell
python -m venv .wheel-env
.wheel-env\Scripts\python -m pip install dist\online_store-1.0.0-py3-none-any.whl
.wheel-env\Scripts\python -c "import store_api; print(store_api.__doc__)"
```

## Docker

```powershell
docker build -t online-store:1.0 .
docker run --rm -p 8000:8000 -e ENVIRONMENT=production online-store:1.0
```

Для контейнера з постійною SQLite-базою використовуйте Compose: сервіс передає `DATABASE_URL` та монтує named volume у `/app/data`.

```powershell
docker compose up --build -d
Invoke-RestMethod http://localhost:8000/health
docker compose logs -f online-store
docker compose down
```

Дані named volume зберігаються після зупинки контейнера. Image збирається у два етапи, запускає застосунок від непривілейованого користувача та має Docker `HEALTHCHECK` для `/health`.

## CI/CD

Workflow `.github/workflows/ci.yml` запускається на кожний push, pull request і вручну через GitHub Actions. Matrix перевіряє Python 3.11 та 3.12: Ruff lint/format, mypy, pytest, wheel і sdist build, smoke-перевірку встановлення wheel, збірку Docker image та HTTP-перевірку `/health` у контейнері зі змінною `ENVIRONMENT=production`. Контейнер автоматично видаляється після перевірки. Wheel публікується як CI artifact; для зеленого статусу потрібен успішний запуск workflow у GitHub.

**Важливо для GitHub:** вміст цієї папки потрібно розмістити в корені окремого репозиторію. Не завантажуйте `Lab_10` як вкладену директорію, інакше GitHub Actions може не побачити `.github/workflows/ci.yml`.

## Git та історія змін

Методичка ЛР1 рекомендує щонайменше три логічні commits. Для окремого репозиторію ЛР10 можна розділити історію так:

1. Зберегти API варіанта 3, persistence та напрацювання ЛР9.
2. Додати package metadata, environment configuration і правила для secrets.
3. Додати Docker/Compose, GitHub Actions і фінальну документацію.

Перед push перегляньте `git status` і `git log --oneline`; не використовуйте батьківський remote лабораторної №2.

## Продовження аналізу ЛР9

Benchmark і профілювання запускаються окремо від API:

```powershell
python -m online_store.benchmark
python -m online_store.profiling --size 100000
python -m online_store.visualize
```

Результати записуються у `results/` і не потрібні для запуску REST API. Візуалізація використовує extra-залежність `charts`.

## Сценарій демонстрації

1. Показати структуру `src/` та продовження проєкту інтернет-магазину з ЛР3–ЛР9.
2. Пояснити `pyproject.toml`, встановлення package та отримання wheel/sdist.
3. Показати `.env.example`, `.gitignore` і конфігурацію через environment variables без публікації secrets.
4. Показати CI workflow та його quality gates/build кроки.
5. Запустити Compose, перевірити `/health`, `/docs`, CRUD і purchase endpoint.
6. Пояснити, як модулі `online_store` зберігають напрацювання ЛР9.
