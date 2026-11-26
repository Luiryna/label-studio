from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('organizations', '0008_organization_token_expires_at')]

    operations = [
        # Existing members keep their current privileges. New members start as annotators.
        migrations.AddField(
            model_name='organizationmember',
            name='role',
            field=models.CharField(
                choices=[('admin', 'Administrator'), ('manager', 'Project Manager'), ('annotator', 'Annotator')],
                default='annotator',
                db_default='admin',
                max_length=16,
            ),
        ),
        migrations.AlterField(
            model_name='organizationmember',
            name='role',
            field=models.CharField(
                choices=[('admin', 'Administrator'), ('manager', 'Project Manager'), ('annotator', 'Annotator')],
                default='annotator',
                db_default='annotator',
                max_length=16,
            ),
        ),
    ]
