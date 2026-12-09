import secrets
from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from django.contrib.auth.models import AbstractUser
from django.db import models
class User(AbstractUser):
    telegram_id = models.BigIntegerField(unique=True)
    display_name = models.CharField(max_length=150)
    is_teacher = models.BooleanField(default=False)

    @property
    def can_create_rooms(self):
        # Configuration is authoritative; the stored flag may predate a restart.
        return self.is_active and self.telegram_id in settings.TEACHER_IDS


def browser_login_id():
    return secrets.token_urlsafe(24)

def browser_login_expiry():
    return timezone.now()+timedelta(minutes=3)

class BrowserLogin(models.Model):
    id=models.CharField(max_length=32,primary_key=True,default=browser_login_id,editable=False)
    verifier_hash=models.CharField(max_length=64)
    display_code=models.CharField(max_length=6)
    status=models.CharField(max_length=10,default='pending',choices=[('pending','Pending'),('approved','Approved'),('denied','Denied'),('consumed','Consumed')])
    confirmed_by=models.ForeignKey(User,null=True,blank=True,on_delete=models.SET_NULL,related_name='+')
    expires_at=models.DateTimeField(default=browser_login_expiry,db_index=True)
