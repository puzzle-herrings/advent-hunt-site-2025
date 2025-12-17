import datetime

from django.db import models
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.utils.text import slugify
import markdown
from solo.models import SingletonModel


class AboutEntry(models.Model):
    title = models.CharField(max_length=255)
    content = models.TextField()
    order_by = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "About Entries"
        ordering = ("order_by",)

    def __str__(self):
        return self.title

    @property
    def slug(self):
        return slugify(self.title, allow_unicode=False)

    @mark_safe
    def render_content(self):
        return markdown.markdown(self.content)


class AttributionsEntry(models.Model):
    title = models.CharField(max_length=255)
    content = models.TextField()
    order_by = models.IntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Attributions Entries"
        ordering = ("order_by",)

    def __str__(self):
        return self.title

    @mark_safe
    def render_content(self):
        return markdown.markdown(self.content)


class UpdateEntry(models.Model):
    content = models.TextField()
    published_at = models.DateTimeField(default=timezone.now)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Update Entries"

    def __str__(self):
        return self.content[:64] + "..."

    @property
    def slug(self):
        return slugify(self.published_at.strftime("%Y%m%d-%H%M%S"), allow_unicode=False)

    @mark_safe
    def render_content(self):
        return markdown.markdown(self.content)


def _wrapup_entry_available_at_default():
    return timezone.now() + timezone.timedelta(days=30)


class StoryContent(SingletonModel):
    prehunt_story = models.TextField(blank=True, default="")
    live_story_preview = models.TextField(blank=True, default="")
    live_story = models.TextField(blank=True, default="")
    secret_story = models.TextField(blank=True, default="")

    # dossiers
    card_shark_dossier = models.TextField(blank=True, default="")
    dancer_dossier = models.TextField(blank=True, default="")
    fortune_teller_dossier = models.TextField(blank=True, default="")
    tycoon_dossier = models.TextField(blank=True, default="")

    # victory
    victory_story = models.TextField(blank=True, default="")
    secret_victory_story = models.TextField(blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @mark_safe
    def render_prehunt_story(self):
        return markdown.markdown(self.prehunt_story)

    @mark_safe
    def render_live_story_preview(self):
        return markdown.markdown(self.live_story_preview)

    @mark_safe
    def render_live_story(self):
        return markdown.markdown(self.live_story)

    @mark_safe
    def render_secret_story(self):
        return markdown.markdown(self.secret_story)

    @mark_safe
    def render_card_shark_dossier(self):
        return markdown.markdown(self.card_shark_dossier)

    @mark_safe
    def render_dancer_dossier(self):
        return markdown.markdown(self.dancer_dossier)

    @mark_safe
    def render_fortune_teller_dossier(self):
        return markdown.markdown(self.fortune_teller_dossier)

    @mark_safe
    def render_tycoon_dossier(self):
        return markdown.markdown(self.tycoon_dossier)

    @mark_safe
    def render_victory_story(self):
        return markdown.markdown(self.victory_story)

    @mark_safe
    def render_secret_victory_story(self):
        return markdown.markdown(self.secret_victory_story)


class WrapupEntry(SingletonModel):
    content = models.TextField()
    available_at = models.DateTimeField(default=_wrapup_entry_available_at_default)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return "Wrapup Entry"

    def is_available_at(self, dt: datetime.datetime):
        return self.available_at <= dt

    @mark_safe
    def render_content(self):
        return markdown.markdown(self.content)
