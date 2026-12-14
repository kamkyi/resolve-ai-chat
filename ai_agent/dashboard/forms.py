from django import forms
from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils.text import slugify

from knowledge.models import Document
from orders.models import RefundPolicy
from shops.models import Shop


class BootstrapMixin:
    """Add Bootstrap classes to every widget."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault("class", "form-check-input")
            elif isinstance(widget, forms.Select):
                widget.attrs.setdefault("class", "form-select")
            else:
                widget.attrs.setdefault("class", "form-control")


class DocumentForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Document
        fields = ["title", "category", "mode", "content", "file", "is_active"]
        widgets = {"content": forms.Textarea(attrs={"rows": 10})}

    def clean_file(self):
        file = self.cleaned_data.get("file")
        limit = settings.KNOWLEDGE_MAX_UPLOAD_MB
        if file and getattr(file, "size", 0) > limit * 1024 * 1024:
            raise forms.ValidationError(f"Files must be {limit} MB or smaller.")
        return file

    def clean(self):
        data = super().clean()
        if not data.get("content", "").strip() and not data.get("file"):
            raise forms.ValidationError("Paste the text or upload a file.")
        return data


class ShopSettingsForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Shop
        fields = ["name", "support_email", "support_phone"]


class RefundPolicyForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = RefundPolicy
        fields = ["window_days", "auto_approve_enabled", "auto_approve_max_amount", "max_refunds_per_customer_90d"]
        labels = {
            "window_days": "Refund window (days after delivery)",
            "auto_approve_enabled": "Approve eligible refunds automatically",
            "auto_approve_max_amount": "Automatic approval limit (amount)",
            "max_refunds_per_customer_90d": "Max refunds per customer in 90 days before staff review",
        }


class ShopCreateForm(BootstrapMixin, forms.Form):
    """Platform CMS: create a shop and its owner in one step."""

    name = forms.CharField(max_length=100, label="Shop name")
    support_email = forms.EmailField(required=False)
    support_phone = forms.CharField(max_length=30, required=False)
    owner_email = forms.EmailField(help_text="The owner signs in with this email. An existing account is reused.")
    owner_first_name = forms.CharField(max_length=150, required=False, label="Owner first name")
    owner_last_name = forms.CharField(max_length=150, required=False, label="Owner last name")
    owner_password = forms.CharField(
        widget=forms.PasswordInput, required=False, label="Owner password",
        help_text="Required for a new account. Leave empty to keep an existing account's password.",
    )

    def clean_name(self):
        name = self.cleaned_data["name"]
        if Shop.objects.filter(slug=slugify(name)).exists():
            raise forms.ValidationError("A shop with this name already exists.")
        return name

    def clean(self):
        data = super().clean()
        email = data.get("owner_email")
        if email and not self.existing_owner(email):
            password = data.get("owner_password")
            if not password:
                self.add_error("owner_password", "A password is required for a new owner account.")
            else:
                try:
                    validate_password(password, User(username=email, email=email))
                except forms.ValidationError as exc:
                    self.add_error("owner_password", exc)
        return data

    @staticmethod
    def existing_owner(email):
        return User.objects.filter(username__iexact=email).first() or User.objects.filter(email__iexact=email).first()

    @transaction.atomic
    def save(self):
        data = self.cleaned_data
        owner = self.existing_owner(data["owner_email"])
        if owner is None:
            owner = User.objects.create_user(
                username=data["owner_email"], email=data["owner_email"], password=data["owner_password"],
                first_name=data["owner_first_name"], last_name=data["owner_last_name"],
            )
        return Shop.objects.create(
            name=data["name"], owner=owner,
            support_email=data["support_email"], support_phone=data["support_phone"],
        )


class ShopEditForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Shop
        fields = ["name", "slug", "owner", "support_email", "support_phone", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["owner"].queryset = User.objects.filter(is_active=True).order_by("username")
