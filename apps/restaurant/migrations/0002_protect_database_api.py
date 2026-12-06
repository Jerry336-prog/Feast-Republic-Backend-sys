from django.db import migrations


def protect_database(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    labels = {
        "accounts",
        "menu",
        "cart",
        "orders",
        "payments",
        "deliveries",
        "promotions",
        "notifications",
        "restaurant",
        "auth",
        "admin",
        "sessions",
        "token_blacklist",
        "contenttypes",
    }
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            "SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated')"
        )
        roles = [row[0] for row in cursor.fetchall()]
        tables = {
            model._meta.db_table
            for model in apps.get_models(include_auto_created=True)
            if model._meta.app_label in labels and model._meta.managed
        }
        for table in sorted(tables):
            quoted = schema_editor.quote_name(table)
            cursor.execute(f"ALTER TABLE {quoted} ENABLE ROW LEVEL SECURITY")
            for role in roles:
                cursor.execute(
                    f"REVOKE ALL PRIVILEGES ON TABLE {quoted} FROM {schema_editor.quote_name(role)}"
                )


class Migration(migrations.Migration):
    dependencies = [
        ("restaurant", "0001_initial"),
        ("accounts", "0002_initial"),
        ("menu", "0001_initial"),
        ("cart", "0001_initial"),
        ("orders", "0002_initial"),
        ("payments", "0001_initial"),
        ("deliveries", "0002_initial"),
        ("promotions", "0001_initial"),
        ("notifications", "0002_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("admin", "0003_logentry_add_action_flag_choices"),
        ("sessions", "0001_initial"),
        ("token_blacklist", "0013_alter_blacklistedtoken_options_and_more"),
    ]
    operations = [migrations.RunPython(protect_database, migrations.RunPython.noop)]
