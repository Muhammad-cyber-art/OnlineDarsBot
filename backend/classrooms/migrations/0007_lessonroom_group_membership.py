import django.db.models.deletion
from django.db import migrations, models


def link_existing_room_groups(apps, schema_editor):
    LessonRoom = apps.get_model('classrooms', 'LessonRoom')
    TelegramGroup = apps.get_model('classrooms', 'TelegramGroup')
    for room in LessonRoom.objects.filter(telegram_chat_id__isnull=False, group__isnull=True):
        group = TelegramGroup.objects.filter(chat_id=room.telegram_chat_id).first()
        if group:
            room.group_id = group.pk
            room.save(update_fields=['group'])


class Migration(migrations.Migration):

    dependencies = [
        ('classrooms', '0006_telegramgroup'),
    ]

    operations = [
        migrations.AddField(
            model_name='telegramgroup',
            name='invite_link',
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name='lessonroom',
            name='group',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='rooms', to='classrooms.telegramgroup'),
        ),
        migrations.AddField(
            model_name='lessonroom',
            name='require_group_membership',
            field=models.BooleanField(default=True),
        ),
        migrations.RunPython(link_existing_room_groups, migrations.RunPython.noop),
    ]

