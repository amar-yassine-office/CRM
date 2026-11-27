# Create your models here.
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class LeadSource(TimeStampedModel):
    class ChannelType(models.TextChoices):
        INBOUND = "inbound", "Inbound"
        OUTBOUND = "outbound", "Outbound"
        PARTNER = "partner", "Partner / Referral"
        EVENT = "event", "Event / Launch"
        PAID_ADS = "paid_ads", "Paid Ads"

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    channel = models.CharField(
        max_length=20,
        choices=ChannelType.choices,
        default=ChannelType.INBOUND,
    )
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Lead Source"
        verbose_name_plural = "Lead Sources"

    def __str__(self):
        return self.name


class Lead(TimeStampedModel):
    class SegmentType(models.TextChoices):
        B2C = "b2c", "Individual / Consumer (B2C)"
        B2B = "b2b", "Distributor / Retailer / Enterprise (B2B)"

    class Status(models.TextChoices):
        NEW = "new", "New"
        CONTACTED = "contacted", "Contacted"
        QUALIFIED = "qualified", "Qualified"
        UNQUALIFIED = "unqualified", "Unqualified"
        CONVERTED = "converted", "Converted"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    # الهوية الأساسية والتواصل
    full_name = models.CharField(max_length=160)
    email = models.EmailField(db_index=True)
    phone = models.CharField(max_length=30, blank=True, db_index=True)
    job_title = models.CharField(max_length=120, blank=True)

    # معلومات الشركة (مهمة جداً في مسار B2B)
    company_name = models.CharField(max_length=180, blank=True, db_index=True)
    country = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, blank=True)

    # التصنيف والتقييم والحالة
    segment = models.CharField(
        max_length=10,
        choices=SegmentType.choices,
        default=SegmentType.B2C,
        db_index=True,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NEW,
        db_index=True,
    )
    priority = models.CharField(
        max_length=15,
        choices=Priority.choices,
        default=Priority.MEDIUM,
    )
    score = models.PositiveSmallIntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Lead qualification score from 0 to 100",
    )

    # اهتمامات الهواتف والكميات التقديرية
    interested_model = models.CharField(
        max_length=150,
        blank=True,
        help_text="Target smartphone model or product line",
    )
    estimated_quantity = models.PositiveIntegerField(
        default=1,
        help_text="1 for B2C unit, or bulk units for B2B distributors",
    )
    estimated_budget = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )

    # العلاقات
    source = models.ForeignKey(
        LeadSource,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="leads",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_leads",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_leads",
    )

    # تتبع التفاعل والمتابعة
    last_contacted_at = models.DateTimeField(null=True, blank=True)
    next_follow_up_at = models.DateTimeField(null=True, blank=True, db_index=True)
    disqualification_reason = models.CharField(max_length=255, blank=True)
    is_archived = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Lead"
        verbose_name_plural = "Leads"
        indexes = [
            models.Index(fields=["status", "segment"]),
            models.Index(fields=["assigned_to", "status"]),
        ]

    def __str__(self):
        label = f"{self.full_name}"
        if self.company_name:
            label += f" ({self.company_name})"
        return label

    @property
    def is_converted(self) -> bool:
        return self.status == self.Status.CONVERTED or hasattr(self, "conversion")


class LeadNote(TimeStampedModel):
    lead = models.ForeignKey(
        Lead,
        on_delete=models.CASCADE,
        related_name="notes",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="lead_notes",
    )
    content = models.TextField()
    is_pinned = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_pinned", "-created_at"]
        verbose_name = "Lead Note"
        verbose_name_plural = "Lead Notes"

    def __str__(self):
        return f"Note on {self.lead_id} by {self.author_id}"


class LeadConversion(models.Model):
    lead = models.OneToOneField(
        Lead,
        on_delete=models.PROTECT,
        related_name="conversion",
    )
    converted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="lead_conversions",
    )
    converted_at = models.DateTimeField(default=timezone.now, db_index=True)

    # حقول مرجعية تُربط لاحقاً عند إنشاء تطبيقات contacts و deals
    # يمكن إبقاؤها كـ UUID/Integer أو ForeignKey بمجرد جاهزية تلك التطبيقات
    converted_account_id = models.PositiveBigIntegerField(null=True, blank=True)
    converted_contact_id = models.PositiveBigIntegerField(null=True, blank=True)
    converted_deal_id = models.PositiveBigIntegerField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-converted_at"]
        verbose_name = "Lead Conversion"
        verbose_name_plural = "Lead Conversions"

    def __str__(self):
        return f"Conversion #{self.pk} for Lead #{self.lead_id}"
