"""
Celery application configuration for InvestTrack.
"""
import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("investtrack")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
