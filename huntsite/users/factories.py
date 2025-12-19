import random

from django.conf import settings
from django.db.models.signals import post_save
import factory
from faker import Faker

from huntsite.puzzles.signals import create_user_puzzle_state
from huntsite.users.models import User, normalize_team_name

fake = Faker()


_used_team_names: set[str] | None = None


# Note: not thread-safe; meant for serial use in tests only.
def _ensure_team_name_cache() -> set[str]:
    global _used_team_names
    if _used_team_names is None:
        _used_team_names = set(User.objects.values_list("team_name_compare", flat=True))
    return _used_team_names


def _team_name_text_factory() -> str:
    words = fake.words(nb=random.randint(1, 3))
    return f"{' '.join(word.title() for word in words)}"


def unique_team_name_text_factory() -> str:
    """Requires all users to be created via UserFactory for this to be correctly tracked."""
    used = _ensure_team_name_cache()
    base = _team_name_text_factory()
    name, compare_key = normalize_team_name(base)
    suffix = 2
    while compare_key in used:
        name = f"{base} ({suffix})"
        name, compare_key = normalize_team_name(name)
        suffix += 1
    used.add(compare_key)
    return name


def team_members_text_factory() -> str:
    nb = random.randint(1, 3)
    return ", ".join(fake.first_name() for _ in range(nb))


NO_EMAIL_ADDRESSES = object()


@factory.django.mute_signals(post_save)
class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = settings.AUTH_USER_MODEL
        skip_postgeneration_save = True

    username = factory.Sequence(lambda n: f"user{n}")
    email = factory.Faker("email")

    team_name = factory.LazyFunction(unique_team_name_text_factory)
    profile = factory.RelatedFactory("huntsite.users.factories.TeamProfileFactory", "user")

    @factory.post_generation
    def password(obj, create, extracted, **kwargs):
        if extracted:
            obj.set_password(extracted)
        else:
            obj.set_unusable_password()
        obj.save()

    @factory.post_generation
    def email_addresses(obj, create, extracted, **kwargs):
        if extracted is NO_EMAIL_ADDRESSES:
            return
        obj.emailaddress_set.create(email=obj.email, primary=True, verified=False)
        if extracted:
            emails = set(extracted).difference({obj.email})
            for email in emails:
                obj.emailaddress_set.create(email=email, primary=False, verified=False)

    @factory.post_generation
    def puzzle_state(obj, create, extracted, **kwargs):
        if not create:
            return
        create_user_puzzle_state(sender=settings.AUTH_USER_MODEL, instance=obj, created=True)


@factory.django.mute_signals(post_save)
class TeamProfileFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "users.TeamProfile"

    user = factory.SubFactory(UserFactory, profile=None)
    members = factory.LazyFunction(team_members_text_factory)


class EmailAddressFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "account.EmailAddress"

    user = factory.SubFactory(UserFactory)
    email = factory.Faker("email")
