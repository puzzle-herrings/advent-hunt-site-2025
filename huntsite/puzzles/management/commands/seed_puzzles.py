from datetime import datetime, timedelta, timezone
from string import ascii_uppercase

from django.core.management.base import BaseCommand
from django.db import transaction

from huntsite.puzzles.models import Puzzle, PuzzleType


class Command(BaseCommand):
    help = "Seed placeholder puzzle records for production."

    def handle(self, *args, **options):
        created = 0
        existing = 0

        with transaction.atomic():
            # Create feeders
            for calendar_day in range(1, 25):
                available_at = datetime(
                    year=2025,
                    month=12,
                    day=1,
                    hour=11,
                    minute=0,
                    second=0,
                    tzinfo=timezone.utc,
                ) + timedelta(days=calendar_day - 1)
                defaults = {
                    "title": f"Feeder {calendar_day}",
                    "slug": f"feeder-{calendar_day}",
                    "answer": f"ANSWER {ascii_uppercase[calendar_day - 1]}",
                    "pdf_url": "https://storage.adventhunt.com/PLACEHOLDER.pdf",
                    "available_at": available_at,
                    "canned_hints_available_at": available_at + timedelta(days=1),
                }
                puzzle, was_created = Puzzle.objects.get_or_create(
                    puzzle_type=PuzzleType.FEEDER,
                    calendar_day=calendar_day,
                    defaults=defaults,
                )

                if was_created:
                    puzzle.full_clean()
                    puzzle.save()
                    created += 1
                    self.stdout.write(self.style.SUCCESS(f"Created {puzzle.slug}"))
                else:
                    existing += 1
                    self.stdout.write(f"Skipped existing puzzle {puzzle.slug}")

            # Create metas
            meta_icons = ["🤶", "🦌", "🧸", "☃️"]
            for meta_index in range(1, 5):
                defaults = {
                    "title": f"Meta {meta_index}",
                    "slug": f"meta-{meta_index}",
                    "answer": f"METAPUZZLE {ascii_uppercase[meta_index - 1]}",
                    "pdf_url": "https://storage.adventhunt.com/PLACEHOLDER.pdf",
                    "icon": meta_icons[meta_index - 1],
                    "pre_story_content": f"This is the pre-story content for Meta {meta_index}.",
                    "post_story_content": f"This is the post-story content for Meta {meta_index}.",
                    "canned_hints_available_at": datetime(
                        year=2025,
                        month=12,
                        day=25,
                        hour=11,
                        minute=0,
                        second=0,
                        tzinfo=timezone.utc,
                    ),
                }
                puzzle, was_created = Puzzle.objects.get_or_create(
                    puzzle_type=PuzzleType.META,
                    meta_index=meta_index,
                    defaults=defaults,
                )

                if was_created:
                    puzzle.full_clean()
                    puzzle.save()
                    created += 1
                    self.stdout.write(self.style.SUCCESS(f"Created {puzzle.slug}"))
                else:
                    existing += 1
                    self.stdout.write(f"Skipped existing puzzle {puzzle.slug}")

            # Create secret meta
            defaults = {
                "title": "Secret Meta",
                "slug": "secret-meta",
                "answer": "SECRET META ANSWER",
                "pdf_url": "https://storage.adventhunt.com/PLACEHOLDER.pdf",
                "icon": "🔎",
                "pre_story_content": "This is the pre-story content for the Secret Meta.",
                "post_story_content": "This is the post-story content for the Secret Meta.",
            }
            puzzle, was_created = Puzzle.objects.get_or_create(
                puzzle_type=PuzzleType.SECRET_META,
                defaults=defaults,
            )
            if was_created:
                puzzle.full_clean()
                puzzle.save()
                created += 1
                self.stdout.write(self.style.SUCCESS(f"Created {puzzle.slug}"))
            else:
                existing += 1
                self.stdout.write(f"Skipped existing puzzle {puzzle.slug}")

            # Create supermeta
            defaults = {
                "title": "Supermeta",
                "slug": "supermeta",
                "answer": "SUPERMETA ANSWER",
                "secret_answer": "SUPERMETA SECRET ANSWER",
                "pdf_url": "https://storage.adventhunt.com/PLACEHOLDER.pdf",
                "icon": "❗",
                "pre_story_content": "This is the pre-story content for the Supermeta.",
                "auto_unlock_at": datetime(
                    year=2025,
                    month=12,
                    day=29,
                    hour=11,
                    minute=0,
                    second=0,
                    tzinfo=timezone.utc,
                ),
            }
            puzzle, was_created = Puzzle.objects.get_or_create(
                puzzle_type=PuzzleType.SUPERMETA,
                defaults=defaults,
            )
            if was_created:
                puzzle.full_clean()
                puzzle.save()
                created += 1
                self.stdout.write(self.style.SUCCESS(f"Created {puzzle.slug}"))
            else:
                existing += 1
                self.stdout.write(f"Skipped existing puzzle {puzzle.slug}")

        self.stdout.write(
            self.style.SUCCESS(
                f"Finished seeding puzzles: created {created}, skipped {existing} existing."
            )
        )
