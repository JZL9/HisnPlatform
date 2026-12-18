from django import forms

from .models import ContactMessage


class BootstrapFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput, forms.CheckboxSelectMultiple, forms.RadioSelect)):
                css_class = "form-check-input"
            elif isinstance(widget, forms.Select):
                css_class = "form-select"
            else:
                css_class = "form-control"
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {css_class}".strip()

    def full_clean(self):
        super().full_clean()
        for name in self.errors:
            if name not in self.fields:
                continue
            widget = self.fields[name].widget
            if "is-invalid" not in widget.attrs.get("class", ""):
                widget.attrs["class"] = f"{widget.attrs.get('class', '')} is-invalid".strip()
            widget.attrs["aria-invalid"] = "true"
            widget.attrs["aria-describedby"] = f"{self[name].auto_id}_error"


class ContactForm(BootstrapFormMixin, forms.ModelForm):
    # Left empty by people; bots that fill every field are dropped quietly.
    website = forms.CharField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = ContactMessage
        fields = ("topic", "name", "email", "message")
        widgets = {"topic": forms.RadioSelect,"message": forms.Textarea(attrs={"rows": 6, "maxlength": 2000}),
                   "email": forms.EmailInput(attrs={"dir": "ltr", "autocomplete": "email"}),
                   "name": forms.TextInput(attrs={"autocomplete": "name"})}
