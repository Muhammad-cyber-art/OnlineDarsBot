from django.db import migrations, models


def seed_existing_groups(apps, schema_editor):
    LessonRoom = apps.get_model('classrooms', 'LessonRoom')
    TelegramGroup = apps.get_model('classrooms', 'TelegramGroup')
    for room in LessonRoom.objects.filter(telegram_chat_id__isnull=False).select_related('teacher'):
        TelegramGroup.objects.update_or_create(
            chat_id=room.telegram_chat_id,
            defaults={
                'title': (room.telegram_chat_title or 'Telegram guruh')[:255],
                'chat_type': 'supergroup' if str(room.telegram_chat_id).startswith('-100') else 'group',
                'bot_status': 'administrator',
                'is_active': True,
                'added_by_telegram_id': room.teacher.telegram_id if room.teacher and room.teacher.telegram_id > 0 else None,
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ('classrooms', '0005_lessonroom_floor_granted_mic_lessonroom_floor_user_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='TelegramGroup',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('chat_id', models.BigIntegerField(unique=True)),
                ('title', models.CharField(blank=True, max_length=255)),
                ('chat_type', models.CharField(default='group', max_length=20)),
                ('bot_status', models.CharField(default='member', max_length=20)),
                ('is_active', models.BooleanField(default=True)),
                ('added_by_telegram_id', models.BigIntegerField(blank=True, null=True)),
                ('member_count', models.PositiveIntegerField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.RunPython(seed_existing_groups, migrations.RunPython.noop),
    ]
