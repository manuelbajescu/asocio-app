"""The `telefon` filter: phone numbers grouped for reading (loaded as a builtin, see settings.TEMPLATES)."""
from django import template

from accounts.telefon import formateaza

register = template.Library()


@register.filter
def telefon(value):
    """Group a phone number: 0722 123 456. An email, a name or an empty value stays as it is.

    Also accepts a contact that is either an email or a phone, and a user (shown by name, email or phone).
    """
    return formateaza(str(value)) if value else value
