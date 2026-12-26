from django.db import migrations, models


def sync_existing_floor_members(apps, schema_editor):
    LessonRoom = apps.get_model('classrooms', 'LessonRoom')
    RoomMembership = apps.get_model('classrooms', 'RoomMembership')
    for room in LessonRoom.objects.filter(floor_user_id__isnull=False):
        RoomMembership.objects.filter(room_id=room.pk, user_id=room.floor_user_id, kicked=False).update(
            on_floor=True,
            floor_granted_mic=room.floor_granted_mic,
        )


class Migration(migrations.Migration):

    dependencies = [
        ('classrooms', '0007_lessonroom_group_membership'),
    ]

    operations = [
        migrations.AddField(
            model_name='roommembership',
            name='on_floor',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='roommembership',
            name='floor_granted_mic',
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(sync_existing_floor_members, migrations.RunPython.noop),
    ]
