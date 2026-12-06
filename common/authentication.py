from rest_framework.authentication import SessionAuthentication
from rest_framework_simplejwt.authentication import JWTAuthentication


class CookieJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            SessionAuthentication().enforce_csrf(request)
        raw = request.COOKIES.get("feast_access")
        if not raw:
            return None
        token = self.get_validated_token(raw)
        return self.get_user(token), token
