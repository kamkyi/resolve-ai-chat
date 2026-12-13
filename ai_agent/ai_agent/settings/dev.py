"""Local development settings."""

from .base import *  # noqa: F401,F403
from .base import os

DEBUG = os.getenv('DJANGO_DEBUG', 'True').lower() == 'true'
