from django import forms
from django.utils import timezone

from apps.accounts.models import User
from apps.billing.models import PaymentMethod
from apps.core.models import GymSettings
from apps.members.models import Member, SignupRequest
from apps.memberships.models import Plan, Promotion

from .forms_utils import StyledForm, StyledModelForm, style_widget, styled_formfield


class MemberForm(StyledModelForm):
    create_app_access = forms.BooleanField(label="Crear acceso a la app (usuario: DNI, contraseña: DNI)",
                                           required=False, initial=True)

    class Meta:
        model = Member
        fields = ["first_name", "last_name", "dni", "email", "phone", "birth_date", "sex", "height_cm", "address",
                  "photo", "goal", "trainer", "status", "emergency_name", "emergency_phone", "medical_notes",
                  "medical_clearance_until", "medical_clearance_file", "joined_at", "source", "notes"]
        formfield_callback = styled_formfield

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["trainer"].queryset = User.objects.filter(role=User.Role.TRAINER, is_active=True)
        # Obligatorios para todos los socios (en la base siguen siendo opcionales por los socios viejos).
        for campo in ("dni", "email", "birth_date"):
            self.fields[campo].required = True
            self.fields[campo].widget.attrs["required"] = True
        if self.instance.pk:
            self.fields.pop("create_app_access")

    def clean_dni(self):
        dni = (self.cleaned_data.get("dni") or "").strip().replace(".", "").replace(" ", "").upper()
        if not dni.isalnum() or not 6 <= len(dni) <= 12:   # admite pasaportes de socios extranjeros
            raise forms.ValidationError("Ingresá el DNI sin puntos ni espacios.")
        return dni


class SellMembershipForm(StyledForm):
    member = forms.ModelChoiceField(label="Socio", queryset=Member.objects.all())
    plan = forms.ModelChoiceField(label="Plan", queryset=Plan.objects.filter(is_active=True))
    start_date = forms.DateField(label="Desde", required=False, widget=forms.DateInput(attrs={"type": "date"}),
                                 help_text="Vacío = continúa la membresía actual o empieza hoy")
    discount_percent = forms.DecimalField(label="Descuento manual (%)", required=False, min_value=0, max_value=100,
                                          initial=0)
    promotion = forms.ModelChoiceField(label="Promoción", queryset=Promotion.objects.none(), required=False,
                                       empty_label="Sin promoción")
    auto_renew = forms.BooleanField(label="Renovación automática", required=False)
    charge_enrollment = forms.BooleanField(label="Cobrar matrícula", required=False)
    pay_now = forms.BooleanField(label="Registrar el pago ahora", required=False, initial=True)
    pay_method = forms.ModelChoiceField(label="Medio de pago", queryset=PaymentMethod.objects.filter(is_active=True),
                                        required=False)
    pay_amount = forms.DecimalField(label="Importe recibido", required=False,
                                    help_text="Vacío = total. Si es menor queda saldo pendiente.")
    notes = forms.CharField(label="Notas", required=False)

    def __init__(self, *a, user=None, **kw):
        super().__init__(*a, **kw)
        self.fields["auto_renew"].initial = GymSettings.get().auto_renew_default
        today = timezone.localdate()
        self.fields["promotion"].queryset = Promotion.objects.filter(is_active=True, starts_on__lte=today).exclude(
            ends_on__lt=today)
        if user is not None and not user.can("discounts"):
            del self.fields["discount_percent"]
        if user is not None and not user.can("promotions_apply"):
            del self.fields["promotion"]

    def clean(self):
        c = super().clean()
        if c.get("pay_now") and not c.get("pay_method"):
            self.add_error("pay_method", "Elegí el medio de pago.")
        promo, member, plan = c.get("promotion"), c.get("member"), c.get("plan")
        if promo and member and plan:
            problem = promo.problem_for(plan, member)
            if problem:
                self.add_error("promotion", problem)
        return c


class PaymentForm(StyledForm):
    amount = forms.DecimalField(label="Importe", min_value=0.01)
    method = forms.ModelChoiceField(label="Medio de pago", queryset=PaymentMethod.objects.filter(is_active=True))
    reference = forms.CharField(label="Referencia / comprobante", required=False)
    notes = forms.CharField(label="Notas", required=False)


class FreezeForm(StyledForm):
    start_date = forms.DateField(label="Desde", widget=forms.DateInput(attrs={"type": "date"}),
                                 initial=timezone.localdate)
    end_date = forms.DateField(label="Hasta", widget=forms.DateInput(attrs={"type": "date"}))
    reason = forms.CharField(label="Motivo", required=False)


class CashOpenForm(StyledForm):
    opening_amount = forms.DecimalField(label="Efectivo inicial en caja", min_value=0, initial=0)


class CashCloseForm(StyledForm):
    closing_amount = forms.DecimalField(label="Efectivo contado", min_value=0)
    notes = forms.CharField(label="Notas", required=False)


class GymSettingsForm(StyledModelForm):
    class Meta:
        model = GymSettings
        # La apariencia del login se edita en su propia pantalla (Configuración → Apariencia del login)
        exclude = ("checkin_key", "login_theme", "login_image")
        formfield_callback = styled_formfield
        widgets = {"mp_access_token": forms.PasswordInput(render_value=True),
                   "arca_webhook_token": forms.PasswordInput(render_value=True)}


class NoteForm(StyledForm):
    text = forms.CharField(label="Nota", widget=forms.Textarea(attrs={"rows": 2}))
    visible_to_member = forms.BooleanField(label="Visible para el alumno", required=False)


# ----------------------------------------------------------------- apariencia del login
class LoginAppearanceForm(StyledForm):
    """Edita GymSettings.login_theme (JSON) y la foto de fondo. Ver apps/core/login_theme.py."""

    def __init__(self, *args, tema=None, **kwargs):
        from apps.core import login_theme as lt

        super().__init__(*args, **kwargs)
        fuentes = [(f, f) for f in lt.FUENTES]
        f = self.fields
        f["estilo"] = forms.ChoiceField(label="Estilo del fondo", choices=lt.ESTILOS)
        f["usar_marca"] = forms.BooleanField(label="Usar el color principal del gimnasio en el fondo", required=False)
        f["color_desde"] = forms.CharField(label="Color del fondo (arriba)", required=False)
        f["color_hasta"] = forms.CharField(label="Color del fondo (abajo)")
        f["color_texto"] = forms.CharField(label="Color del texto sobre el fondo")
        f["usar_marca_boton"] = forms.BooleanField(label="Botón con el color principal", required=False)
        f["color_boton"] = forms.CharField(label="Color del botón", required=False)
        f["oscurecer_foto"] = forms.IntegerField(label="Oscurecer la foto (%)", min_value=0, max_value=90)
        f["login_image"] = forms.ImageField(label="Foto de fondo", required=False,
                                            help_text="Horizontal, de al menos 1600 px de ancho. Se usa con el estilo «Foto de fondo».")
        f["quitar_foto"] = forms.BooleanField(label="Quitar la foto actual", required=False)
        f["fuente_titulos"] = forms.ChoiceField(label="Tipografía de títulos", choices=fuentes)
        f["fuente_textos"] = forms.ChoiceField(label="Tipografía de textos", choices=fuentes)
        f["bordes"] = forms.ChoiceField(label="Bordes de botones y tarjetas", choices=lt.BORDES)
        f["titulo_app"] = forms.CharField(label="Título del login de la app", max_length=80, required=False,
                                          help_text="Vacío = el nombre del gimnasio.")
        f["bajada_app"] = forms.CharField(label="Bajada del login de la app", max_length=160, required=False)
        f["titulo_panel"] = forms.CharField(label="Título del login del panel", max_length=90, required=False)
        f["bajada_panel"] = forms.CharField(label="Bajada del login del panel", max_length=180, required=False)
        f["animacion"] = forms.BooleanField(label="Animación (parallax con el mouse y el scroll)", required=False)
        f["mostrar_tarjetas"] = forms.BooleanField(label="Mostrar tarjetas flotantes", required=False)
        for i in range(1, lt.MAX_TARJETAS + 1):
            f[f"t{i}_icono"] = forms.ChoiceField(label=f"Tarjeta {i}: ícono", choices=lt.ICONOS, required=False)
            f[f"t{i}_titulo"] = forms.CharField(label="Título", max_length=40, required=False)
            f[f"t{i}_texto"] = forms.CharField(label="Texto", max_length=60, required=False)
            f[f"t{i}_color"] = forms.CharField(label="Color", required=False)
        for nombre in ("color_desde", "color_hasta", "color_texto", "color_boton") + tuple(
                f"t{i}_color" for i in range(1, lt.MAX_TARJETAS + 1)):
            f[nombre].widget = forms.TextInput(attrs={"type": "color"})
        f["oscurecer_foto"].widget = forms.NumberInput(attrs={"type": "range", "min": 0, "max": 90, "step": 5})
        for nombre, campo in f.items():
            style_widget(campo, nombre)
        if tema is not None and not self.is_bound:
            self.initial.update(self.inicial_desde(tema))

    @staticmethod
    def inicial_desde(t):
        ini = {k: t[k] for k in ("estilo", "color_hasta", "color_texto", "oscurecer_foto", "fuente_titulos",
                                 "fuente_textos", "bordes", "titulo_app", "bajada_app", "titulo_panel", "bajada_panel",
                                 "animacion", "mostrar_tarjetas")}
        ini["usar_marca"] = not t["color_desde"]
        ini["color_desde"] = t["color_desde"] or t["marca"]
        ini["usar_marca_boton"] = not t["color_boton"]
        ini["color_boton"] = t["color_boton"] or t["marca"]
        for i, c in enumerate(t["tarjetas"], start=1):
            ini.update({f"t{i}_icono": c["icono"], f"t{i}_titulo": c["titulo"], f"t{i}_texto": c["texto"],
                        f"t{i}_color": c["color"]})
        return ini

    def tema(self):
        """Datos limpios -> dict para GymSettings.login_theme (se vuelve a normalizar al guardar)."""
        from apps.core import login_theme as lt

        d = self.cleaned_data
        tema = {k: d.get(k) for k in ("estilo", "color_hasta", "color_texto", "oscurecer_foto", "fuente_titulos",
                                      "fuente_textos", "bordes", "titulo_app", "bajada_app", "titulo_panel",
                                      "bajada_panel", "animacion", "mostrar_tarjetas")}
        tema["color_desde"] = "" if d.get("usar_marca") else d.get("color_desde", "")
        tema["color_boton"] = "" if d.get("usar_marca_boton") else d.get("color_boton", "")
        tema["tarjetas"] = [{"icono": d.get(f"t{i}_icono"), "titulo": d.get(f"t{i}_titulo"), "texto": d.get(f"t{i}_texto"),
                             "color": d.get(f"t{i}_color")} for i in range(1, lt.MAX_TARJETAS + 1)
                            if (d.get(f"t{i}_titulo") or "").strip()]
        return lt.normalizar(tema)


# ----------------------------------------------------------------- solicitudes de alta
class SignupForm(forms.ModelForm):
    """Formulario público (/alta/). `website` es una trampa para bots: un humano no lo ve ni lo completa."""
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    class Meta:
        model = SignupRequest
        fields = ["first_name", "last_name", "dni", "email", "phone", "birth_date", "sex", "goal", "plan", "start_date",
                  "medical_notes", "emergency_name", "emergency_phone", "message", "accepted_terms"]
        formfield_callback = styled_formfield
        widgets = {"medical_notes": forms.Textarea(attrs={"rows": 2}), "message": forms.Textarea(attrs={"rows": 2})}
        labels = {"accepted_terms": "Acepto que el gimnasio use estos datos para gestionar mi alta"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["plan"].queryset = Plan.objects.filter(is_active=True).order_by("order", "price")
        self.fields["plan"].empty_label = "Todavía no sé, lo hablo en recepción"
        self.fields["plan"].label_from_instance = lambda p: f"{p.name} · $ {p.price:,.0f}".replace(",", ".")
        self.fields["birth_date"].required = True
        self.fields["accepted_terms"].required = True
        self.fields["start_date"].help_text = "Opcional. Si no elegís, arranca cuando aprueben tu alta."

    def clean_dni(self):
        dni = "".join(ch for ch in self.cleaned_data["dni"] if ch.isdigit())
        if not 6 <= len(dni) <= 9:
            raise forms.ValidationError("Ingresá tu DNI sin puntos (solo números).")
        if SignupRequest.objects.filter(dni=dni, status=SignupRequest.Status.PENDING).exists():
            raise forms.ValidationError("Ya hay una solicitud pendiente con este DNI. Te avisamos cuando la revisen.")
        return dni

    def clean_start_date(self):
        d = self.cleaned_data.get("start_date")
        if d and d < timezone.localdate():
            raise forms.ValidationError("Elegí una fecha de hoy en adelante.")
        return d

    def clean_website(self):
        if self.cleaned_data.get("website"):
            raise forms.ValidationError("Solicitud inválida.")
        return ""


class AcceptSignupForm(StyledForm):
    plan = forms.ModelChoiceField(label="Plan", queryset=Plan.objects.none(), required=False,
                                  empty_label="Sin plan por ahora (solo crear el socio)")
    start_date = forms.DateField(label="Inicio de la membresía", required=False,
                                 widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    charge_enrollment = forms.BooleanField(label="Cobrar matrícula", required=False)
    notify = forms.BooleanField(label="Avisarle por email que fue aprobada", required=False, initial=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["plan"].queryset = Plan.objects.filter(is_active=True).order_by("order", "price")
        style_widget(self.fields["start_date"])


class RejectSignupForm(StyledForm):
    reason = forms.CharField(label="Motivo (opcional)", max_length=200, required=False)
    notify = forms.BooleanField(label="Avisarle por email", required=False)
