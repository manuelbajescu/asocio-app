from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q

from .telefon import normalizeaza


class EmailOrPhoneBackend(ModelBackend):
    """Log in with email or phone number (the form's `username` field)."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or not password:
            return None
        User = get_user_model()
        ident = username.strip()
        user = User.objects.filter(Q(email__iexact=ident) | Q(telefon=normalizeaza(ident))).first()
        if user is None:
            User().set_password(password)  # constant time, like ModelBackend
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
