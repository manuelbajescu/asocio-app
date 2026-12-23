from django.shortcuts import redirect

from asociatie.permisiuni import poate

from . import servicii

# What stays open until the first acceptance: reading and accepting, the association's data (they go into the
# agreement), one's own account, help and leaving.
LIBERE = {
    "acord_gazduire", "acord_gazduire_acceptat", "asociatie", "asociatie_editeaza", "profil", "profil_date",
    "profil_limba", "parola", "ghid", "problema_noua", "problema_trimisa", "login", "logout", "set_language", "healthz",
}


class AcordGazduire:
    """The president first accepts the data processing agreement, then uses the app.

    Only the first time: a newer version is announced on every page but blocks nothing, because the accepted one stays
    in force. Only pages are redirected; a form already filled in is never lost.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if self._pagina_oprita(request) and self._mai_are_de_acceptat(request.user):
            return redirect("acord_gazduire")
        return None

    @staticmethod
    def _pagina_oprita(request) -> bool:
        if request.method != "GET" or request.headers.get("x-requested-with"):
            return False
        return request.resolver_match.url_name not in LIBERE

    @staticmethod
    def _mai_are_de_acceptat(user) -> bool:
        if servicii.curent() is None or not user.is_authenticated:
            return False
        return poate(user, "accepta_acordul_gazduirii") and servicii.asteapta() == "prima"
