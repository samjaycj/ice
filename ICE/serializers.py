from rest_framework import serializers

class CRMBBPackageChangeSerializer(serializers.Serializer):
    source = serializers.CharField()
    bb_id = serializers.CharField()
    new_package = serializers.CharField()
