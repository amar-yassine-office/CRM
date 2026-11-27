import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "crm.settings")

app = Celery("crm")

# تحميل إعدادات Celery التي تبدأ بـ CELERY_ من settings.py
app.config_from_object("django.conf:settings", namespace="CELERY")

# اكتشاف ملفات tasks.py تلقائياً في جميع تطبيقات Django المسجلة
app.autodiscover_tasks()
