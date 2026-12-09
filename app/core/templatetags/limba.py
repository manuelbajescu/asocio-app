"""Template filters for the bilingual interface (loaded as a builtin, see settings.TEMPLATES)."""
from django import template
from django.utils import translation

register = template.Library()


@register.filter
def lower_ro(value):
    """Lowercase only in Romanian, where month and weekday names are written in lowercase.

    In English, "December" and "Thursday" keep their capital letter.
    """
    if translation.get_language() == "en":
        return value
    return str(value).lower()
