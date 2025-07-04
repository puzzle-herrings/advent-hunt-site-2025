import random

from django.conf import settings
from django.db.models.signals import post_save
from django.utils import timezone
import factory
import factory.fuzzy
from faker import Faker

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
    answer_normalized = factory.LazyAttribute(lambda obj: obj.answer.upper())
    label = ""
    message = ""


class FeederInfoFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "puzzles.FeederInfo"

    puzzle = factory.SubFactory(PuzzleFactory)
    calendar_day = factory.fuzzy.FuzzyInteger(1, 24)
    available_at = factory.LazyFunction(timezone.now)


class FeederPuzzleFactory(PuzzleFactory):
    feeder_info = factory.RelatedFactory(FeederInfoFactory, "puzzle")


class MetaInfoFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "puzzles.MetaInfo"

    puzzle = factory.SubFactory(PuzzleFactory)
    icon = factory.Faker("emoji")


class MetaPuzzleFactory(PuzzleFactory):
    meta_info = factory.RelatedFactory(MetaInfoFactory, "puzzle")


class SecretMetaInfoFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "puzzles.SecretMetaInfo"

    puzzle = factory.SubFactory(PuzzleFactory)
    icon = factory.Faker("emoji")


class SecretMetaPuzzleFactory(PuzzleFactory):
    secret_meta_info = factory.RelatedFactory(SecretMetaInfoFactory, "puzzle")


class SuperMetaInfoFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "puzzles.SuperMetaInfo"

    puzzle = factory.SubFactory(PuzzleFactory)
    icon = factory.Faker("emoji")


class SuperMetaPuzzleFactory(PuzzleFactory):
    supermeta_info = factory.RelatedFactory(SuperMetaInfoFactory, "puzzle")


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
