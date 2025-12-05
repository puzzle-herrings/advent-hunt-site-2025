# AGENTS.md

## Project Overview

This is a Django application running the website for Advent Puzzle Hunt 2025, a puzzle hunt run in an advent calendar format. This web application will only ever be deployed for this one instance of the event, for approximately two months (December 2025 plus some time before and some time after). There will be exactly 30 puzzles and there will never be any added or deleted. We expect on the order of 1,000 registered users in total. Solves and guesses will vary per puzzle and per user, but last year there were approximately 8,000 solves and 20,000 guesses total across all puzzles and users. We expect this year to be relatively similar.

This application is being deployed on a single node with two workers, with a Postgres production database and a Redis cache. We expect traffic to be distributed but potentially bursty around certain times of day. Reasonable application performance from the perspective of being reliable for solvers is critical.

## Development

- Use `uv run` if you need to run Python command line in the this project's virtual environment
- Run `just test` if you need to run the test suite
- Run `just format` after making code changes. You may need to run it twice to pass if djlint has to reformat something.

## Code style preferences

- Function-based views, in the style of ["Django Views — The Right Way](https://spookylukey.github.io/django-views-the-right-way/)
- Readability and simplicity over premature optimization. Duplicate code used two or three times is preferable over complicated abstractions and forced code reuse.
