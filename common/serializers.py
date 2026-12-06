from rest_framework import serializers


class ModelSerializer(serializers.ModelSerializer):
    """Expose decimal monetary fields as JSON numbers, not display strings."""

    serializer_field_mapping = {**serializers.ModelSerializer.serializer_field_mapping}

    def build_standard_field(self, field_name, model_field):
        field_class, kwargs = super().build_standard_field(field_name, model_field)
        if issubclass(field_class, serializers.DecimalField):
            kwargs["coerce_to_string"] = False
        return field_class, kwargs


class Money(serializers.DecimalField):
    def __init__(self, **kwargs):
        super().__init__(
            max_digits=12, decimal_places=2, coerce_to_string=False, **kwargs
        )
