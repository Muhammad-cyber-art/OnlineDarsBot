"""Configuration preflight; does not pretend to test real WebRTC connectivity."""
from urllib.parse import urlsplit
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

class Command(BaseCommand):
    help='Validate production media configuration without printing credentials.'
    def handle(self,*args,**options):
        errors=[]
        if settings.LOCAL_DEV or settings.LOCAL_DEMO_ENABLED or settings.DEBUG:
            errors.append('LOCAL_DEV, LOCAL_DEMO_ENABLED and DEBUG must be disabled.')
        for label,value,scheme in [('APP_URL',settings.APP_URL,'https'),('LIVEKIT_PUBLIC_URL',settings.LIVEKIT_PUBLIC_URL,'wss')]:
            parsed=urlsplit(value)
            host=parsed.hostname or ''
            if (parsed.scheme!=scheme or not host or host in ('localhost','127.0.0.1','::1') or
                    host.endswith('.example.com') or host.endswith('.example') or parsed.username or parsed.password or parsed.query or parsed.fragment):
                errors.append(label+' requires a real public '+scheme+' origin.')
        if urlsplit(settings.APP_URL).hostname not in settings.ALLOWED_HOSTS:
            errors.append('APP_URL hostname must be listed in ALLOWED_HOSTS.')
        if settings.DATABASES['default']['ENGINE']!='django.db.backends.postgresql':
            errors.append('Production requires PostgreSQL.')
        if settings.CACHES['default']['BACKEND']!='django.core.cache.backends.redis.RedisCache':
            errors.append('Production requires Redis for shared state.')
        if not settings.LIVEKIT_API_KEY or len(settings.LIVEKIT_API_SECRET)<32 or 'replace' in settings.LIVEKIT_API_SECRET:
            errors.append('Configure matching LiveKit API credentials with a secret of at least 32 characters.')
        if errors:
            raise CommandError('\n'.join(errors))
        self.stdout.write(self.style.SUCCESS('Production media configuration passed.'))
        self.stdout.write('Still verify trusted TLS, matching deploy hostnames/API key, firewall/NAT and two-device media. Use TURN where direct connectivity fails.')
