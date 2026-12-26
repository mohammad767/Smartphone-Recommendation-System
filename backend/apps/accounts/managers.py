from django.contrib.auth.base_user import BaseUserManager


class UserManager(BaseUserManager):

    def create_user(self, phone=None, password=None, **extra_fields):

        phone = str(phone or '').strip() or None
        if not phone:
            email = (extra_fields.get("email") or "").strip().lower()
            if not email:
                raise ValueError("A phone number or email is required")
            extra_fields["email"] = email

        user = self.model(
            phone=phone,
            **extra_fields
        )

        user.set_password(password)
        user.save(using=self._db)

        return user


    def create_superuser(self, phone, password=None, **extra_fields):

        extra_fields.setdefault(
            "is_staff",
            True
        )

        extra_fields.setdefault(
            "is_superuser",
            True
        )

        extra_fields.setdefault(
            "is_active",
            True
        )


        if extra_fields.get("is_staff") is not True:
            raise ValueError(
                "Superuser must have is_staff=True"
            )


        if extra_fields.get("is_superuser") is not True:
            raise ValueError(
                "Superuser must have is_superuser=True"
            )


        return self.create_user(
            phone,
            password,
            **extra_fields
        )