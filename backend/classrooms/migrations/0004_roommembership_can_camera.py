from django.db import migrations, models

def enable_presenters(apps,schema_editor):
    apps.get_model('classrooms','RoomMembership').objects.filter(role__in=['teacher','admin']).update(can_camera=True)

class Migration(migrations.Migration):
    dependencies=[('classrooms','0003_lessonroom_telegram_chat_title')]
    operations=[
        migrations.AddField(model_name='roommembership',name='can_camera',field=models.BooleanField(default=False)),
        migrations.RunPython(enable_presenters,migrations.RunPython.noop),
    ]
