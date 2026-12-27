from rest_framework import serializers


class ChatRequestSerializer(serializers.Serializer):
    prompt = serializers.CharField()
    # en / hi / es — defaults to English server-side.
    language = serializers.CharField(required=False, default="en", allow_blank=True)


class SymptomRequestSerializer(serializers.Serializer):
    symptoms = serializers.CharField()
    language = serializers.CharField(required=False, default="en", allow_blank=True)


class AIReplySerializer(serializers.Serializer):
    reply = serializers.CharField()
    language = serializers.CharField()


class TriageTurnSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=4000)
    # Opaque state returned by the previous turn; omit to start a session.
    state = serializers.JSONField(required=False, allow_null=True)
