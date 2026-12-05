from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('combos', '0002_comboitem_comprado_comboitem_comprado_por_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='ordencombo',
            name='foto_entrega_parcial',
            field=models.ImageField(
                blank=True, null=True,
                help_text='Segunda constancia: completación de una entrega parcial',
                upload_to='combos/entregas/%Y/%m/'),
        ),
        migrations.AddField(
            model_name='ordencombo',
            name='combo_personalizado',
            field=models.BooleanField(
                default=False,
                help_text='El combo fue editado tras crearse esta orden (personalizado)'),
        ),
    ]
