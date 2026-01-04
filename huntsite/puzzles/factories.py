import random

from django.conf import settings
from django.utils import timezone
import factory
import factory.fuzzy
from faker import Faker

from huntsite.puzzles.models import PuzzleType

fake = Faker()

MOCK_PUZZLES = [
    f"{settings.SITE_DOMAIN}/static/mock_puzzles/{mock_file.name}"
    for mock_file in (settings.BASE_DIR / "static" / "mock_puzzles").glob("*.pdf")
]


def title_text_factory() -> str:
    nb = random.randint(2, 5)
    return " ".join(fake.word() for _ in range(nb)).title()


def answer_text_factory() -> str:
    nb = random.randint(1, 2)
    return " ".join(fake.word() for _ in range(nb)).upper()


class PuzzleFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "puzzles.Puzzle"
        skip_postgeneration_save = True

    title = factory.LazyFunction(title_text_factory)
    slug = factory.Faker("slug")
    answer = factory.LazyFunction(answer_text_factory)
    pdf_url = factory.fuzzy.FuzzyChoice(MOCK_PUZZLES)
    solution_pdf_url = factory.fuzzy.FuzzyChoice(MOCK_PUZZLES)
    secret_solution_pdf_url = factory.fuzzy.FuzzyChoice(MOCK_PUZZLES)

    @factory.post_generation
    def intermediate_answers(self, create, extracted, **kwargs):
        if not create:
            return
        if extracted:
            for item in extracted:
                if isinstance(item, dict):
                    IntermediateAnswerFactory(puzzle=self, **item)
                elif isinstance(item, str):
                    IntermediateAnswerFactory(puzzle=self, answer=item)
                elif isinstance(item, tuple):
                    IntermediateAnswerFactory(puzzle=self, answer=item[0], label=item[1])
                else:
                    IntermediateAnswerFactory(puzzle=self, answer=item)


class IntermediateAnswerFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "puzzles.IntermediateAnswer"

    puzzle = factory.SubFactory(PuzzleFactory)
    answer = factory.LazyFunction(answer_text_factory)
    label = ""
    message = ""


class FeederPuzzleFactory(PuzzleFactory):
    puzzle_type = PuzzleType.FEEDER
    calendar_day = factory.Sequence(lambda n: n + 1)
    available_at = factory.LazyFunction(timezone.now)


class MetaPuzzleFactory(PuzzleFactory):
    puzzle_type = PuzzleType.META
    icon = factory.Faker("emoji")
    meta_index = factory.Sequence(lambda n: n + 1)
    pre_story_content = factory.Faker("paragraph", nb_sentences=4)
    post_story_content = factory.Faker("paragraph", nb_sentences=3)

    @factory.post_generation
    def _post_story_content_intro(self, create, extracted, **kwargs):
        if not create:
            return
        self.post_story_content = " ".join(
            (
                (
                    f'It turns out you just need some <span class="answer">{self.answer}</span> '
                    "to solve the puzzle!"
                ).strip(),
                self.post_story_content,
            )
        )
        self.save()


class SecretMetaPuzzleFactory(PuzzleFactory):
    puzzle_type = PuzzleType.SECRET_META
    icon = factory.Faker("emoji")
    meta_index = factory.fuzzy.FuzzyInteger(1, 4)
    pre_story_content = factory.Faker("paragraph", nb_sentences=4)
    post_story_content = factory.Faker("paragraph", nb_sentences=3)

    @factory.post_generation
    def _post_story_content_intro(self, create, extracted, **kwargs):
        if not create:
            return
        self.post_story_content = " ".join(
            (
                (
                    f'It turns out you just need some <span class="answer">{self.answer}</span> '
                    "to solve the puzzle!"
                ).strip(),
                self.post_story_content,
            )
        )
        self.save()


class SuperMetaPuzzleFactory(PuzzleFactory):
    puzzle_type = PuzzleType.SUPERMETA
    icon = factory.Faker("emoji")
    secret_answer = factory.LazyFunction(answer_text_factory)
    pre_story_content = factory.Faker("paragraph", nb_sentences=4)
    auto_unlock_at = factory.LazyFunction(lambda: timezone.now() + timezone.timedelta(days=29))


class CannedHintFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "puzzles.CannedHint"

    puzzle = factory.SubFactory(PuzzleFactory)
    keywords = factory.Faker("word")
    text = factory.Faker("sentence")


def clipboard_data_text_factory() -> str:
    nb = random.randint(3, 10)
    return "\n".join(fake.sentence() for _ in range(nb))


class ClipboardDataFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "puzzles.ClipboardData"

    puzzle = factory.SubFactory(PuzzleFactory)
    text = factory.LazyFunction(clipboard_data_text_factory)


class ExternalLinkFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "puzzles.ExternalLink"

    puzzle = factory.SubFactory(PuzzleFactory)
    description = factory.Faker("sentence")
    url = "https://example.com"


class ErratumFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "puzzles.Erratum"

    puzzle = factory.SubFactory(PuzzleFactory)
    text = factory.Faker("paragraph")


def attributions_entry_content_factory():
    return "\n".join("- " + fake.sentence() for _ in range(3))


class PuzzleAttributionsEntryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "puzzles.PuzzleAttributionsEntry"

    puzzle = factory.SubFactory(PuzzleFactory)
    content = factory.LazyFunction(attributions_entry_content_factory)


class TestsolveFactory(factory.django.DjangoModelFactory):
    __test__ = False  # Prevent pytest from trying to test this factory

    class Meta:
        model = "puzzles.Testsolve"

    puzzle = factory.SubFactory(PuzzleFactory)
    user = factory.SubFactory("huntsite.users.factories.UserFactory")
