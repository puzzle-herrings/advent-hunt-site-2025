# app/signals.py
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from huntsite.content.models import UpdateEntry
from huntsite.content.utils import invalidate_has_any_update_entries


@receiver(post_save, sender=UpdateEntry)
def update_entry_saved(sender, **kwargs):
    invalidate_has_any_update_entries()


@receiver(post_delete, sender=UpdateEntry)
def update_entry_deleted(sender, **kwargs):
    invalidate_has_any_update_entries()
