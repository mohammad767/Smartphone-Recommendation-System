from rest_framework import serializers
from django.contrib.auth import get_user_model

from .models import (
    PHONE_VALIDATOR,
)


User = get_user_model()


class CaptchaFields(serializers.Serializer):
    captcha_id = serializers.UUIDField(required=False)
    captcha_answer = serializers.RegexField(r"^[0-9]{5}$", required=False, write_only=True)


class RequestOTPSerializer(CaptchaFields):

    phone = serializers.CharField(max_length=13, required=False)
    email = serializers.EmailField(max_length=254, required=False)


    def validate_phone(self, value):

        PHONE_VALIDATOR(value)
        if value.startswith("+98") and not value.startswith("+989"):
            raise serializers.ValidationError("Invalid mobile number.")

        # normalize phone number
        if value.startswith("+98"):
            value = "0" + value[3:]

        return value


    def validate(self, attrs):

        if ("phone" in attrs) == ("email" in attrs):
            raise serializers.ValidationError("Provide either phone or email.")
        if "email" in attrs:
            attrs["email"] = attrs["email"].lower()
        return attrs


class VerifyOTPSerializer(CaptchaFields):

    temp_token = serializers.UUIDField()

    otp = serializers.CharField(
        max_length=6,
        min_length=6
    )


    def validate_otp(self, value):

        if not value.isdigit():

            raise serializers.ValidationError(
                "OTP must contain only numbers."
            )

        return value



class UserReadSerializer(serializers.ModelSerializer):

    class Meta:

        model = User

        fields = [
            "id",
            "full_name",
            "phone",
            "email",
            "birth_date",
            "profile_img",
            "is_active",
            "is_staff",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "phone",
            "is_active",
            "is_staff",
            "created_at",
            "updated_at",
        ]



class UserUpdateSerializer(serializers.ModelSerializer):

    class Meta:

        model = User

        fields = [
            "full_name",
            "email",
            "birth_date",
            "profile_img",
        ]

        read_only_fields = [
            "phone",
        ]


    def validate_email(self, value):

        if self.instance and not self.instance.phone and value != self.instance.email:
            raise serializers.ValidationError("Login email cannot be changed here.")
        if value == "":
            return None

        return value