import random

from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction
from django.utils import timezone
from environs import Env
from loguru import logger
from tqdm import tqdm, trange

from huntsite.content import factories as content_factories
from huntsite.puzzles import factories as puzzle_factories
from huntsite.puzzles import services as puzzle_services
from huntsite.users import factories as team_factories

env = Env()
env.read_env()

ANY_PROGRESS_PROP = 0.8
PUZZLE_STARTED_PROP = 0.6
PUZZLE_SOLVED_PROP = 0.75
SECRET_SOLVED_PROP = 0.50
INCORRECTED_GUESS_MAX = 10
TESTSOLVE_PROP = 0.3

PASSWORD = env.str("DEMO_DATA_PASSWORD", "hohohomerrychristmas!")


class Command(BaseCommand):
    def add_arguments(self, parser: CommandParser) -> None:
        super().add_arguments(parser)
        # Arguments
        # Options
        parser.add_argument(
            "--day-offset",
            action="store",
            dest="day_offset",
            default=18,
            type=int,
            help=(
                "How many days to offset the start of the hunt relative to now. 0 offset means"
                "puzzle day 1 is released now."
            ),
        )
        parser.add_argument(
            "--num-users",
            action="store",
            dest="num_users",
            default=50,
            type=int,
            help=("Number of regular users to create."),
        )

    def handle(self, *args, **options):
        with transaction.atomic():
            # Feeder puzzles
            logger.info("Creating feeder puzzles...")
            puzzles = []
            for i in trange(24):
                puzzles.append(
                    puzzle_factories.FeederPuzzleFactory(
                        available_at=(
                            timezone.now() - timezone.timedelta(days=1 + options["day_offset"] - i)
                        ),
                        calendar_day=i + 1,
                    )
                )

            # Some puzzles have secret answers
            puzzles_with_secrets = []
            for i in range(0, 24, 4):
                puzzles[i].secret_answer = puzzle_factories.answer_text_factory()
                puzzles[i].full_clean()
                puzzles[i].save()
                puzzles_with_secrets.append(puzzles[i])

            # Puzzle zero has some intermediate answers
            for _ in range(7):
                puzzle_factories.IntermediateAnswerFactory(puzzle=puzzles[0])

            # Puzzle zero has some canned hints available
            puzzles[0].canned_hints_available_at = timezone.now() - timezone.timedelta(days=1)
            puzzles[0].full_clean()
            puzzles[0].save()
            for i in range(3):
                puzzle_factories.CannedHintFactory(puzzle=puzzles[0])

            # Puzzle one has a canned hints but not yet available
            puzzles[1].canned_hints_available_at = timezone.now() + timezone.timedelta(days=3)
            puzzles[1].full_clean()
            puzzles[1].save()
            puzzle_factories.CannedHintFactory(puzzle=puzzles[1])

            # Puzzle zero has some errata
            for i in range(3):
                puzzle_factories.ErratumFactory(
                    puzzle=puzzles[0],
                    published_at=timezone.now() + timezone.timedelta(seconds=i * 10),
                )

            # Puzzle zero has some clipboard data
            puzzle_factories.ClipboardDataFactory(puzzle=puzzles[0])

            # Puzzle one has an external link
            puzzle_factories.ExternalLinkFactory(
                puzzle=puzzles[1],
                html='<i class="bi bi-file-earmark-spreadsheet"></i>',
                description="Template spreadsheet available",
            )

            # Create metapuzzles
            metas = []
            for i, icon in enumerate(["🤶", "🦌", "🧸", "☃️"]):
                metas.append(puzzle_factories.MetaPuzzleFactory(icon=icon, meta_index=i + 1))

            # Create the secret meta
            secret_meta = puzzle_factories.SecretMetaPuzzleFactory(icon="❓")

            # Secret meta has 50 intermediate answers
            for _ in range(50):
                puzzle_factories.IntermediateAnswerFactory(puzzle=secret_meta)

            # Create the supermeta
            supermeta = puzzle_factories.SuperMetaPuzzleFactory(icon="🎅")

            # Test users
            logger.info("Creating test users...")
            testers = []
            for i in trange(10):
                testers.append(
                    team_factories.UserFactory(
                        username=f"tester{i}", password=PASSWORD, is_tester=True
                    )
                )
            supertesters = []
            for i in trange(10):
                supertesters.append(
                    team_factories.UserFactory(
                        username=f"supertester{i}",
                        password=PASSWORD,
                        is_supertester=True,
                    )
                )

            # Teams
            logger.info("Creating regular users...")
            users = []
            for i in trange(options["num_users"]):
                users.append(team_factories.UserFactory(username=f"user{i}", password=PASSWORD))

            # Past testers
            logger.info("Creating past tester users...")
            past_testers = []
            for i in trange(5):
                past_testers.append(
                    team_factories.UserFactory(
                        username=f"pasttester{i}",
                        password=PASSWORD,
                        was_tester=True,
                    )
                )

            # Inactive users
            logger.info("Creating inactive users...")
            for i in trange(3):
                team_factories.UserFactory(
                    username=f"inactive{i}", password=PASSWORD, is_active=False
                )

            # Make guesses
            logger.info("Creating guesses...")
            for user in tqdm(users + past_testers):
                if random.random() > ANY_PROGRESS_PROP:
                    # This user has no progress, skip
                    continue
                for puzzle in puzzles:
                    if puzzle.available_at > timezone.now():
                        # Puzzle is not yet available
                        continue
                    if random.random() < PUZZLE_STARTED_PROP:
                        # Incorrect guesses
                        for _ in range(random.randint(0, INCORRECTED_GUESS_MAX)):
                            puzzle_services.guess_submit(
                                puzzle=puzzle,
                                user=user,
                                guess_text=puzzle_factories.answer_text_factory(),
                            )
                        if random.random() < PUZZLE_SOLVED_PROP:
                            puzzle_services.guess_submit(
                                puzzle=puzzle, user=user, guess_text=puzzle.answer
                            )
                        if puzzle.secret_answer and random.random() < SECRET_SOLVED_PROP:
                            # Also solve the secret answer
                            puzzle_services.guess_submit(
                                puzzle=puzzle, user=user, guess_text=puzzle.secret_answer
                            )

            # Make secret meta guesses
            logger.info("Creating secret meta guesses...")
            secret_meta_intermediates = tuple(
                intermediate.answer for intermediate in secret_meta.intermediate_answers.all()
            )
            for user in tqdm(users + past_testers):
                puzzle_state = user.puzzle_state
                puzzle_state.refresh_from_db()
                if puzzle_state.has_secret_meta_unlocked:
                    if random.random() < PUZZLE_STARTED_PROP:
                        # Incorrect guesses
                        for _ in range(random.randint(0, INCORRECTED_GUESS_MAX)):
                            puzzle_services.guess_submit(
                                puzzle=secret_meta,
                                user=user,
                                guess_text=puzzle_factories.answer_text_factory(),
                            )
                        # Intermediate guesses
                        num_intermediate_guesses = random.randint(
                            0, len(secret_meta_intermediates)
                        )
                        for guess_text in random.sample(
                            secret_meta_intermediates, num_intermediate_guesses
                        ):
                            puzzle_services.guess_submit(
                                puzzle=secret_meta, user=user, guess_text=guess_text
                            )

                        if random.random() < PUZZLE_SOLVED_PROP:
                            puzzle_services.guess_submit(
                                puzzle=secret_meta, user=user, guess_text=secret_meta.answer
                            )

            # Create testsolves for past testers
            logger.info("Creating test solves for past testers...")
            for user in tqdm(past_testers):
                for puzzle in puzzles:
                    if user == past_testers[0]:
                        # First past tester tested all puzzles
                        puzzle_factories.TestsolveFactory(
                            puzzle=puzzle, user=user, hide_solve=True
                        )
                    elif random.random() < TESTSOLVE_PROP:
                        puzzle_factories.TestsolveFactory(puzzle=puzzle, user=user)
            for puzzle in metas + [secret_meta, supermeta]:
                puzzle_factories.TestsolveFactory(
                    puzzle=puzzle, user=past_testers[0], hide_solve=True
                )

            # First past tester solved all puzzles
            for puzzle in puzzles + metas + [secret_meta, supermeta]:
                puzzle_services.guess_submit(
                    puzzle=puzzle,
                    user=past_testers[0],
                    guess_text=puzzle.answer,
                )
                if puzzle.secret_answer:
                    puzzle_services.guess_submit(
                        puzzle=puzzle,
                        user=past_testers[0],
                        guess_text=puzzle.secret_answer,
                    )

            # Make content
            logger.info("Creating about page content...")
            for about_entry_title in tqdm(
                [
                    "What is a puzzle hunt?",
                    "What is the format for this hunt?",
                    "How difficult is this hunt?",
                    "Who made this hunt?",
                ]
            ):
                content_factories.AboutEntryFactory(title=about_entry_title)

            logger.info("Creating attributions content...")
            content_factories.AttributionsEntryFactory(title="General")
            puzzle_factories.PuzzleAttributionsEntryFactory(puzzle=puzzles[1])
            puzzle_factories.PuzzleAttributionsEntryFactory(puzzle=puzzles[4])
            puzzle_factories.PuzzleAttributionsEntryFactory(puzzle=puzzles[8])

            logger.info("Creating updates content...")
            for i in range(5):
                content_factories.UpdateEntryFactory(
                    published_at=timezone.now() - timezone.timedelta(days=i)
                )

            logger.info("Creating story content...")
            content_factories.StoryContentFactory()

        logger.success("create_demo_data complete.")
