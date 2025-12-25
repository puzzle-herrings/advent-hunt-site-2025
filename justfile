# Print this help documentation
help:
  just --list

# Sync requirements
sync:
    uv sync

# Run the development server
run:
    uv run manage.py runserver

# Make migrations
makemigrations:
    uv run manage.py makemigrations

# Make migrations and run them
migrate: makemigrations
    uv run manage.py migrate

# Drop the development sqlite database
drop-db:
    rm db.sqlite3 || true

# Delete all migrations and regenerate them. Blunt instrument for squashing migrations. Will drop the database.
delete-migrations: drop-db
    for app in content core dev organizers puzzles teams users; do \
        rm huntsite/$app/migrations/0*.py || true; \
    done

# Collect static files
collectstatic:
    uv run manage.py collectstatic --noinput

# Lint the project
lint:
    uv run ruff format --check
    uv run ruff check
    uv run djlint templates --check
    uv run djlint templates --lint


# Autoformat the project
format:
    uv run ruff format
    uv run ruff check --fix --extend-fixable=F
    uv run djlint templates --reformat

# Run tests
test *args:
    DEPLOY_ENVIRONMENT=test uv run pytest {{args}}

coverage:
    DEPLOY_ENVIRONMENT=test uv run coverage run -m pytest
    uv run coverage report -m
    uv run coverage html

createsuperuser:
    uv run manage.py createsuperuser --noinput

demo-data *args:
    uv run manage.py create_demo_data {{args}}

seed-puzzles:
    uv run manage.py seed_puzzles

# Locust load testing - browsing
locust-browsing:
    uv run locust -f scripts/locustfile.py --tags browsing

# Locust load testing - solving
locust-solving:
    uv run locust -f scripts/locustfile.py --tags solving
