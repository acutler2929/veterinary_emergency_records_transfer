from django.conf import settings
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from .models import Profile
from .normalize import normalize_email

@receiver(pre_save, sender=settings.AUTH_USER_MODEL)
def lowercase_email(sender, instance, raw=False, **kwargs):
    # Every save path (admin, createsuperuser, sign-up, shell) stores emails in lower case.
    if not raw:
        instance.email = normalize_email(instance.email)

@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, raw=False, **kwargs):
    # Fixture loads bring their own profiles.
    if created and not raw:
        Profile.objects.using(kwargs['using']).get_or_create(user=instance)
